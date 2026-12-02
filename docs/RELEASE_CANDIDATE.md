# Source packaging

The package tooling in `aiceo/release_candidate.py` validates a source archive, its direct dependency inventory, required files and SHA-256 manifest. It rejects missing files, private runtime data, unsafe paths and stale checksums. See [Testing](TESTING.md) for reproduction.
