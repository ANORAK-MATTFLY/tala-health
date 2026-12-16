# Shared hospital server

One computer in the hospital analyses the images of several others, over the hospital's own network. **It needs no
internet once installed.** A single computer does not need this: the desktop app already contains its own server.

```
desktop apps ──▶ server (Django) ──▶ Redis (queue, in memory) ──▶ worker (Celery + the model)
                      ▲                                                   │
                      └───────────────── result, through Redis ───────────┘
```

Exams sent at the same time wait their turn. All of it runs in Docker, from [deploy/compose.yaml](../deploy/compose.yaml):
on Linux, or on Windows with Docker Desktop (Redis has no official Windows version, and Celery does not support Windows).

**Before giving it to a hospital:** the Docker image contains Mammo-CLIP, so the same rule applies as for the installers
([licences.md](licences.md)).

## Start it

With the weights in `artifacts/` (see [setup.md](setup.md)):

```bash
make shared-server                                                    # on this computer only, port 8000
HOST=0.0.0.0 TALA_ALLOWED_HOSTS=192.168.1.20 make shared-server       # for the network, at this address
docker exec -it tala-server-1 python manage.py create_hospital        # an account: asks for the name and PIN
```

Then set the server's address in each app, under Réglages. **It uses plain HTTP**: PINs and images can be read on the
network, so put it behind HTTPS before using it with real patient images.

It starts again with Docker. To stop it: `docker compose -f deploy/compose.yaml down`. Adding `--volumes` also deletes the
accounts.

## Install it without internet

On a computer with internet, build for the hospital's type of computer and save everything to one file:

```bash
export DOCKER_DEFAULT_PLATFORM=linux/amd64    # Intel and AMD; needed when building on an Apple computer
docker compose -f deploy/compose.yaml build && docker compose -f deploy/compose.yaml pull redis
docker save tala-server redis:8-alpine | gzip > tala-server.tar.gz
```

On the hospital's computer, where Docker is installed, with that file and `compose.yaml` in the same folder:

```bash
docker load -i tala-server.tar.gz
docker compose up --detach --no-build --wait
```

To open it to the network, put `HOST=0.0.0.0` and `TALA_ALLOWED_HOSTS=<its address>` in a file named `.env` in that folder.

## What to expect

- **Speed**: one exam at a time. A 4-image exam took 20 to 35 seconds on an Apple M4 without its GPU, which Docker cannot
  use. A request waits 2 min 30 at most, so there about 5 exams can be sent at once; the next ones are told to try again.
- **Patient images**: the server never saves them to disk. Redis keeps them in memory only, until the exam is analysed or its request
  gives up, and cannot be reached from the network. Results are deleted once read. Nothing about a patient is stored.
- **If something stops**: when the analysing process crashes, the exam is tried again by itself. When Redis restarts, the
  exams that were waiting are lost and the app asks to send them again.

`docker compose -f deploy/compose.yaml logs worker` shows each exam under a random number, without file names.
