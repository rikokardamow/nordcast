"""The identity every commit made by a job carries.

PROJECT-STARTER section 2: the commit identity is written out in every commit
command, as git options (`-c`), never left to the machine's default. The
noreply address keeps a personal mailbox off the public history. Pushed
commits made before this module kept the old address; pushed history is never
rewritten. Standard library only.
"""

IDENTITY = (
    "-c",
    "user.name=rikokardamow",
    "-c",
    "user.email=236246648+rikokardamow@users.noreply.github.com",
)
