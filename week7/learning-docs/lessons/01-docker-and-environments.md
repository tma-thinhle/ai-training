# 1. Docker and environments

**Status:** Started. The startup walkthrough is covered. Learner comfort is unconfirmed.

## Starting point

The learner asked why the instructor's requirement to run Docker Engine inside Ubuntu WSL mattered. We explained that the Docker engine runs inside Ubuntu WSL, while the repository can stay in its Windows folder. We installed Docker and ran the stack successfully. Begin by connecting that experience to what Compose actually does.

## Planned walkthrough

1. Read the [Compose configuration](../../compose.local.yml) at a high level. Follow `docker compose up --build` as it builds or finds images, starts the services, and waits for dependencies.
2. Pick one component and distinguish the image from the running container. Then use the database volume to explain which files are expected to survive container replacement.
3. Use one runtime setting to show what can vary across local, CI, and staging while using the same application build.

## Checkpoint

Ask the learner to explain in their own words what Compose is waiting for at startup and what happens to saved data if the database container is replaced. Also let the learner say which part they want to revisit.

## Session notes

- **Covered in the lesson:** Docker Engine inside WSL builds and runs containers. An image packages code and dependencies. A container is a running instance of an image. Compose coordinates services using the project configuration. The API and worker share a Week 7 image and start with different commands. The database uses a separate pgvector image.
- **Learner questions and follow-ups:** Why Docker runs inside WSL was raised during setup. Check whether the learner now sees how WSL, Docker Engine, Compose, and the repo fit together.
- **Comfort and next starting point:** Unconfirmed. Start with the question about replacing the API container and where saved reports live. Then explain volumes and runtime settings.
