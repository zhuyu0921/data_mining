# dm-platform backend

Control plane API for the data mining platform.

## Reproducible installs

Dependencies are locked in `uv.lock`. Install with `uv sync --locked`.
The container image is built from that lock file by `docker/api.Dockerfile`;
it vendors a pinned `uv` release and pins the Python base image by digest so
builds are reproducible.

## Offline builds

For the offline installation bundle, build the image once on a networked
build host (`docker build -f docker/api.Dockerfile .`), then ship the image as
a tarball (`docker save`) and load it on the air-gapped host (`docker load`).
No Python packages are fetched from a public index during bundle installation.
For a fully disconnected image build, pre-populate a wheelhouse and point `uv`
at it with `UV_FIND_LINKS` and `--offline`; the lock file pins every version so
the wheelhouse contents are deterministic.
