"""Deploy one immutable image on a staging host and record verification."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

DIGEST = re.compile(r"[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/[a-z0-9/_-]+@sha256:[a-f0-9]{64}")
SHA = re.compile(r"[a-f0-9]{40}")


def run(*command, capture=False, data=None):
    return subprocess.run(command, check=True, text=True, input=data,
                          stdout=subprocess.PIPE if capture else None).stdout


def aws(*args):
    return run("aws", *args, capture=True).strip()


def secret(arn):
    return aws("secretsmanager", "get-secret-value", "--secret-id", arn,
               "--query", "SecretString", "--output", "text")


def write(path, content):
    temporary = path.with_suffix(".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(content)
    temporary.replace(path)


def manifest(image, commit, schema):
    if not DIGEST.fullmatch(image) or not SHA.fullmatch(commit) or not re.fullmatch(r"[a-f0-9]{64}", schema):
        raise ValueError("Expected an ECR digest, commit and schema checksum.")
    return {"image": image, "commit": commit, "schema": schema}


def recovery_plan(previous, current, candidate, recover):
    if current.get("phase") in {"deploying", "intervention-required"}:
        if recover != current["commit"]:
            raise ValueError("Inspect the failed release and pass its commit to authorize roll forward.")
        if current["phase"] == "deploying":
            raise ValueError("Inspect the interrupted deployment and mark it intervention-required first.")
        if candidate["commit"] == recover:
            raise ValueError("Roll forward requires a corrected commit.")
    elif recover:
        raise ValueError("No failed release is awaiting recovery.")
    return previous is None or previous["schema"] != candidate["schema"] or bool(recover)


def env_text(values):
    for value in values.values():
        if not re.fullmatch(r"[a-zA-Z0-9:/._@?&=%+!-]+", value):
            raise ValueError("Invalid environment file value.")
    return "".join(f"{key}={value}\n" for key, value in values.items())


class Host:
    def __init__(self, root):
        self.root = root
        self.config = json.loads((root / "config.json").read_text())
        self.cfg = self.config
        os.environ["AWS_DEFAULT_REGION"] = self.cfg["region"]

    def compose(self, *args, capture=False):
        return run("docker", "compose", "--project-directory", str(self.root),
                   "-f", str(self.root / "compose.yml"), "-f", str(self.root / "compose.aws.yml"),
                   "--env-file", str(self.root / "release.env"),
                   *args, capture=capture)

    def state(self, name):
        path = self.root / (name + ".json")
        return json.loads(path.read_text()) if path.exists() else {}

    def save(self, name, **value):
        write(self.root / (name + ".json"), json.dumps(value) + "\n")

    def configure(self, release):
        cfg = self.cfg
        write(self.root / "release.env", env_text({
            "WEEK7_IMAGE": release["image"], "WEEK7_RELEASE": release["commit"],
            "STAGING_SITE": cfg["site"],
            "AWS_REGION": cfg["region"], "LOG_GROUP": cfg["log_group"],
        }))
        runtime = secret(cfg["runtime_secret"])
        write(self.root / "runtime.env", env_text({
            "WEEK7_AUTH_MODE": "accounts",
            "WEEK7_DATABASE_URL": self.dsn("week7_runtime", runtime),
        }))

    def dsn(self, user, password):
        return (f"postgresql://{user}:{quote(password, safe='')}@{self.cfg['db_host']}:5432/reporting"
                "?sslmode=verify-full&sslrootcert=/etc/week7/rds.pem")

    def release_credentials(self):
        return {
            "WEEK7_RELEASE_REQUESTER_PASSWORD": secret(self.cfg["requester_secret"]),
            "WEEK7_RELEASE_REVIEWER_PASSWORD": secret(self.cfg["reviewer_secret"]),
        }

    def provision(self, release, *, rotate=False):
        fields = {
            **self.release_credentials(),
            "WEEK7_DATABASE_URL": self.dsn("week7_admin", secret(self.cfg["admin_secret"])),
            "WEEK7_RUNTIME_PASSWORD": secret(self.cfg["runtime_secret"]),
        }
        config = self.root / "migration.env"
        try:
            write(config, env_text(fields))
            command = ["docker", "run", "--rm", "--env-file", str(config),
                       "-v", f"{self.root}/rds.pem:/etc/week7/rds.pem:ro", release["image"],
                       "python", "-m", "week7.staging.provision"]
            run(*command, *(["rotate"] if rotate else []))
        finally:
            config.unlink(missing_ok=True)

    def manage_account(self, release, arguments):
        config = self.root / "account-admin.env"
        try:
            write(config, env_text({
                "WEEK7_AUTH_MODE": "accounts",
                "WEEK7_DATABASE_URL": self.dsn("week7_admin", secret(self.cfg["admin_secret"])),
            }))
            terminal = ["-it"] if arguments[0] == "invite" else []
            run("docker", "run", "--rm", *terminal, "--env-file", str(config),
                "-v", f"{self.root}/rds.pem:/etc/week7/rds.pem:ro", release["image"],
                "python", "-m", "week7.setup", *arguments)
        finally:
            config.unlink(missing_ok=True)

    def verify(self, release):
        config = self.root / "check.env"
        try:
            write(config, env_text(self.release_credentials()))
            run("docker", "run", "--rm", "--env-file", str(config),
                "--add-host", self.cfg["site"] + ":host-gateway", release["image"],
                "python", "-m", "week7.release_check", "https://" + self.cfg["site"],
                "--expected-release", release["commit"])
        finally:
            config.unlink(missing_ok=True)

    def start(self, release):
        self.configure(release)
        self.compose("up", "-d", "--remove-orphans")
        self.verify(release)

    def pull(self, image):
        registry = image.split("/", 1)[0]
        password = aws("ecr", "get-login-password")
        run("docker", "login", "--username", "AWS", "--password-stdin", registry, data=password + "\n")
        run("docker", "pull", image)

    def deploy(self, release, recover):
        previous = self.state("last-good") or None
        migration = recovery_plan(previous, self.state("deployment"), release, recover)
        self.save("deployment", phase="deploying", commit=release["commit"])
        try:
            if migration:
                if previous:
                    # Stop accepting new jobs and let the current worker claim drain before DDL.
                    self.compose("stop", "api", "worker")
                self.provision(release)
            self.start(release)
        except (OSError, ValueError, subprocess.CalledProcessError):
            if previous and not migration:
                try:
                    self.start(previous)
                except (OSError, ValueError, subprocess.CalledProcessError):
                    self.save("deployment", phase="intervention-required", commit=release["commit"])
                else:
                    self.save("deployment", phase="rolled-back", commit=release["commit"], restored=previous["commit"])
            else:
                self.save("deployment", phase="intervention-required", commit=release["commit"])
            raise
        self.save("last-good", **release)
        self.save("deployment", phase="verified", commit=release["commit"])

    def probe(self):
        sample = json.loads(self.compose("exec", "-T", "api", "python", "-m", "week7.staging.probe", capture=True))
        print(json.dumps(sample))
        aws("cloudwatch", "put-metric-data", "--namespace", "Week7/Staging",
            "--metric-name", "OldestQueuedSeconds", "--dimensions", "Stack=" + self.cfg["stack"],
            "--value", str(sample["wait_seconds"]), "--unit", "Seconds")


def main():
    import fcntl

    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=("deploy", "probe", "verify", "rotate", "invite", "disable"))
    cli.add_argument("--root", type=Path, default=Path("/opt/week7"))
    cli.add_argument("--image")
    cli.add_argument("--commit")
    cli.add_argument("--recover")
    cli.add_argument("--actor")
    cli.add_argument("--project")
    cli.add_argument("--role", choices=("member", "pm"))
    cli.add_argument("--reactivate", action="store_true")
    args = cli.parse_args()
    host = Host(args.root)
    if args.action == "probe":
        host.probe()
        return
    with (args.root / "operation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "deploy":
            # Read schema from the selected artifact, not from the runner checkout.
            if not DIGEST.fullmatch(args.image or "") or not SHA.fullmatch(args.commit or ""):
                cli.error("An ECR digest and commit are required.")
            host.pull(args.image)
            checksum = run("docker", "run", "--rm", args.image,
                           "sha256sum", "/srv/reporting/week7/schema.sql", capture=True).split()[0]
            host.deploy(manifest(args.image, args.commit, checksum), args.recover)
        else:
            release = host.state("last-good")
            if not release:
                cli.error("No verified deployment exists.")
            if args.action in {"invite", "disable"}:
                if not args.actor or (args.action == "invite" and not (args.project and args.role)):
                    cli.error("Supply an actor and, for invitations, a project and role.")
                arguments = [args.action, args.actor]
                if args.action == "invite":
                    arguments += [args.project, args.role]
                    if args.reactivate:
                        arguments.append("--reactivate")
                host.manage_account(release, arguments)
            elif args.action == "rotate":
                if host.cfg.get("restored"):
                    cli.error("A restore rehearsal shares source secret references. Rotate only on source staging.")
                if host.state("deployment").get("phase") != "verified":
                    cli.error("Recover staging before rotating credentials.")
                host.provision(release, rotate=True)
                host.start(release)
            else:
                host.verify(release)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        detail = str(error) if isinstance(error, ValueError) else type(error).__name__
        raise SystemExit(f"Staging operation failed: {detail}") from None
