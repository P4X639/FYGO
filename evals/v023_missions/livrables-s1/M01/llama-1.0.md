# llama.cpp 1.0.0 – New Features

- **OCP FP8 KV cache** – support for FP8‑based key/value caches that cut memory usage by ~50 % compared with the default FP16 cache. https://computingforgeeks.com/llama-cpp-1-0-whats-new/
- **Host‑memory MoE expert cache** – a new cache for Mixture‑of‑Experts models that keeps expert weights in host RAM and lets you configure the CPU‑share used for cache misses. https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0
- **External PLE shard loading** – ability to load additional GGUF shards (PLE and engram weights) from arbitrary paths, enabling larger models to be split across disks. https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0
- **New llama‑server flags & security hardening** – several new command‑line options and stricter defaults that require an API key when tools or MCP are enabled on non‑loopback addresses. https://computingforgeeks.com/llama-cpp-1-0-whats-new/
- **Semantic versioning & API/ABI stability** – first major release introduces strict semantic‑versioning for both libllama and libggml, with a major bump indicating breaking changes to the public C API and ABI. https://huggingface.co/blog/ggml-org/llama-cpp-v1
