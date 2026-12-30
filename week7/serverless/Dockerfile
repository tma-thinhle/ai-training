ARG BASE_IMAGE=public.ecr.aws/lambda/python:3.12
FROM ${BASE_IMAGE}
ARG RELEASE_SHA=local
USER root
ENV WEEK7_IMAGE_REVISION=${RELEASE_SHA}
COPY week7/requirements.txt /tmp/app-requirements.txt
COPY week7/serverless/requirements.txt /tmp/serverless-requirements.txt
# The tiktoken Linux wheels require a newer glibc than Amazon Linux 2 provides.
RUN python -m pip install --no-cache-dir --only-binary=tiktoken \
    -r /tmp/app-requirements.txt -r /tmp/serverless-requirements.txt
WORKDIR /var/task
COPY week7/ /var/task/week7/
COPY data/documents/ /var/task/data/documents/
COPY data/jira/issues.json /var/task/data/jira/issues.json
USER 10001
CMD ["week7.serverless.entry.api"]
