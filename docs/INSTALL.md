# Start Revision Watch on Linux

The browser window is just the interface. The watcher, policy checks, model and database run on the same machine. Keep the terminal open while you use it. The launcher starts a private numeric loopback service; it does not open a browser automatically.

## First run with Internet available

From the checkout or extracted source folder, on **Linux x86_64** with Python 3.10+, Bash, curl, unzip and sha256sum:

```sh
./scripts/start-console-linux.sh --bootstrap
```

This is the only launcher flag that permits downloads. It reuses archives only if their checksums match, otherwise it downloads the pinned llama.cpp archive from GitHub and the pinned GGUF from Hugging Face, verifies SHA-256, extracts the runtime and starts the local service. Together, the two fetched files are about 509 MB (decimal). Allow about 1.2 GB free for the downloads and extraction. The published executable is an Ubuntu x86_64 build; a compatible glibc host is required.

Open the printed `http://127.0.0.1:PORT/` address **in a browser on the same machine**. Start with the optional example or create a scope on the empty screen. If you want another local database, add `--workspace PATH`. The default is `run/operator-console`, separate from the frozen CLI demo; stopping the server with Ctrl+C does not erase that state. Do not forward or publicly proxy the loopback port.

## Starting again

```sh
./scripts/start-console-linux.sh
```

Ordinary launch does not call setup, fetch archives, or use a hosted model. If the runtime or model is missing, the UI can open and show its local state, but the worker cannot run inference. To use an earlier dependency location, pass `--deps-dir PATH` consistently. Add `--port PORT` only if you need a stable loopback port.

## Install from staged files with no Internet access

Put the pinned `runtime.zip` and `model.gguf` in a directory you control, then run:

```sh
./scripts/start-console-linux.sh --bootstrap-offline --deps-dir /path/to/staged-deps
```

This verifies both files using the same pinned digests as network installation, then extracts the runtime into that directory. A missing or mismatched file stops setup; offline mode never falls back to downloading it. The URLs and digests are readable in [the setup script](../scripts/setup-linux.sh). A plain launch with the same directory does not re-hash the model or reinstall dependencies on each run; keep the installed directory under your control.

## Test coverage and portability

- `python3 scripts/check-console-install-linux.py --cache PATH` starts with empty local operator state and a separate fresh dependency directory containing only the two previously pinned archives. It checks that offline setup verifies and extracts them, the local service reports a ready model, a synthetic signed notice reaches the real model, and only its selected deadline changes. It then checks normal launch with a warm runtime and another empty state, network-opt-in mode with a complete cache, the no-dependency inspection path, and invalid offline archives. The test replaced `curl` with an invocation guard; none of these paths called it.
- Observed on one Linux x86_64 test host with Python 3.12: about **1.5 seconds** from staged-offline launch to model-ready API and **0.17 seconds** from warm launch with a new state directory. The signed example took **2.15 seconds** from submission to a verified one-field commit. Staged timing excludes archive copying and downloading; warm timing excludes inference. A brand-new online fetch was not measured for this launcher version, and first download depends on the host and network.
- **Apple Silicon is not supported here.** [llama.cpp documents Apple Silicon builds](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md), but Revision Watch also uses the Linux parent-death mechanism to supervise the worker and model. Running the same model on a Mac does not establish equivalent stop or supervision behavior. This path requires a separate implementation and acceptance run.
- **Docker is not a verified path.** No container image is shipped. A host port published by Docker is not by itself assurance that this service’s exact numeric loopback and same-origin controls are preserved. A future Linux-container variant should test those controls, workspace ownership, and termination of both the watcher and model. [Docker network documentation](https://docs.docker.com/engine/network/drivers/host/) and [architecture notes](https://docs.docker.com/build/building/multi-platform/) also distinguish Linux host networking and optional Docker Desktop host networking, and note that architecture emulation can be slower.
