FROM ghcr.io/ggml-org/llama.cpp:server@sha256:7a29ee87450829dc927eca94657029b1a62c951acadc4587c91a786b6e7a2c5a
COPY qwen3-4b-instruct-2507-q4_K_M.gguf /model.gguf
