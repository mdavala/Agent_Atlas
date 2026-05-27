# Neysa Velocis Platform FAQs

Date updated: 24th February

## 1. Container Registry Support

### Q1. Does Neysa Velocis Platform support a Container Registry?

No, Neysa Velocis Platform does not currently support a native container registry service.

This capability is currently work in progress. Customers requiring container image hosting must use an external container registry solution until the native offering becomes available.

## 2. Storage Capabilities

### Q2. Does Neysa Velocis support Object Storage?

No, object storage is not currently supported on the Neysa Velocis Platform.

### Q3. Does Neysa Velocis support Block Storage?

Yes, Neysa Velocis supports block storage.

Block storage can be provisioned and attached to virtual machines for persistent storage use cases.

### Q4. What storage type is provided with L4 GPU SKUs?

For the L4 GPU SKU, the storage type provided is NVMe.

Both:

* System (OS) disk
* Data disk

are provisioned on NVMe storage.

## 3. Kubernetes (VKE) Capabilities

### Q5. Does VKE support Auto-scaling of Worker Nodes?

No, auto-scaling of worker nodes is not currently available in VKE.

Customers requesting:

* Auto-scaling based on external events
* Metric-driven scaling
* Dynamic worker node provisioning

should be informed that this feature is not available today.

### Q6. Is eBPF support enabled on VKE Kubernetes clusters?

Yes, eBPF support is enabled on VKE Kubernetes clusters.

This allows customers to deploy and run eBPF-based observability, networking, and security tools, including:

* Advanced network monitoring
* Runtime security instrumentation
* High-performance tracing and telemetry agents
* eBPF-based CNI implementations (where applicable)

Customers leveraging modern cloud-native observability stacks can utilize eBPF capabilities on VKE nodes.

### Q7. Can existing VM-based GPU workloads be migrated to Kubernetes on Velocis?

Yes, workloads currently running on GPU VMs (e.g., L40S instances) can be migrated to Kubernetes clusters provisioned on Velocis.

However:

* Auto-scaling must be handled manually
* Scaling policies based on external metrics are not supported natively

Migration planning should include:

* Node sizing
* GPU allocation strategy
* HA master node setup (if required)

### Q8. What Linux distribution and kernel version run on GPU nodes in VKE?

GPU nodes in VKE run Ubuntu with Linux kernel version 6.8.x.

This provides:

* Modern kernel capabilities
* Enhanced hardware support
* Improved performance and stability for GPU workloads
* Compatibility with recent container runtimes and Kubernetes versions

The 6.8.x kernel branch ensures support for modern GPU drivers and advanced kernel features required for AI/ML workloads.

### Q9. Is BTF enabled on VKE nodes?

Yes, BTF (BPF Type Format) is enabled.

The presence of `/sys/kernel/btf/vmlinux` confirms that BTF support is available.

This enables:

* Advanced eBPF tracing tools
* CO-RE (Compile Once, Run Everywhere) eBPF programs
* Improved compatibility with modern observability tooling

Customers deploying tools such as Cilium, Falco (eBPF mode), or other advanced tracing frameworks can leverage BTF-enabled kernels.

### Q10. Are any kernel lockdown policies enforced on VKE nodes?

No, there are currently no kernel lockdown policies enforced.

This means:

* No restrictions on kernel module loading (subject to standard OS permissions)
* No UEFI Secure Boot–based lockdown enforcement
* No restrictions preventing advanced debugging or observability agents

This configuration provides operational flexibility for customers deploying advanced kernel-level tooling.

Customers with strict compliance requirements should validate whether additional hardening controls are needed at the workload or cluster level.

## 4. GPU Hardware & Availability

### Q11. Which GPU models are currently available in production?

We currently have L4, L40, H100, and H200 in production. The first batch of B300s is expected to arrive in the next few weeks. We also have a limited number of Mi300x available.

### Q12. Can you provide a breakdown of server inventory for each GPU model? And in case inventory is insufficient, can you help with procurement through a third party?

We maintain sufficient inventory based on projections done every month. Share your requirements — the GPU model and number of nodes you need — and we will make sure the capacity is available when you need it.

## 5. Pricing

### Q13. What is the cost breakdown for each GPU model, for both 1 GPU and 8 GPU node configurations?

Pricing is shared on a per-GPU basis by the account team, and is based on the contract duration. Both volumes and tenure are factors in how pricing is structured. Reach out to respective AM to get this pricing quote details.

## 6. Multi-Node Training & Scheduling

### Q14. Do you support multi-node training?

Yes, multi-node training is supported on the Neysa Velocis Platform.

For customers with specific job scheduling requirements, a Slurm header can also be provided to schedule and manage workloads across nodes.

## 7. Infrastructure & Regions

### Q15. Where are the servers hosted? Do you support multiple regions, and how is connectivity managed?

At this time we have one zone operational in Mumbai. A second zone in Bangalore is currently WIP.

## 8. Customer Discovery — AM Intake

Collect the details below from the customer in the very first meeting, before looping in the Presales team. This information is critical for identifying the right GPU type and sizing. Once filled in, share over email to the Presales team before scheduling the first technical call. Track each use case separately if the customer has more than one workload.

---

### 8.1 Text-Only LLM — Inference / Serving

1. **Use Case Name** — What is the application or product this will power?
2. **Model Name** — Which model are they planning to run? (e.g., LLaMA 3, Mistral, Falcon, Gemma, Qwen, Phi, DeepSeek, or custom fine-tuned)
3. **Quantization / Precision** — What precision are they targeting? (FP32, FP16, BF16, FP8, INT8, INT4 / GPTQ / AWQ)
4. **Total Users** — Total number of end users who will access the system
5. **Number of Concurrent Users** — How many users will be simultaneously active at peak?
6. **Requests per Second (Peak)** — Maximum number of requests per second expected during peak load
7. **Requests per Second (Avg)** — Average requests per second under normal operating conditions
8. **Input Token Throughput (Tokens/sec)** — Total input tokens per second across all concurrent requests
9. **Output Token Throughput (Tokens/sec)** — Total output tokens per second across all concurrent requests
10. **Time To First Token — TTFT (ms)** — What is the acceptable latency before the first token is returned?
11. **Time Per Output Token — TPOT (ms)** — Acceptable time per output token for streaming responses?

---

### 8.2 Text + Image (Multimodal / Vision Language Models)

Collect all 11 parameters from **Section 8.1** above, plus the following:

1. **Model Name** — Which VLM are they planning to run? (e.g., LLaVA, InternVL, Qwen-VL, Phi-3 Vision, MiniCPM-V, or custom)
2. **Image Resolution per Request** — What is the resolution of the images being sent as input? (e.g., 224×224, 512×512, 1024×1024)
3. **Number of Images per Request** — Single image or multi-image per prompt? If multi-image, what is the max per request?
4. **Image Input Format** — What format will images be sent in? (JPEG, PNG, WebP, Base64)
5. **Traffic Mix** — Roughly what percentage of requests will be text-only vs. text + image?

---

### 8.3 Image-Only Models (Generation or Vision Inference)

1. **Use Case Name**
2. **Use Case Type** — Image generation (text-to-image / image-to-image) or image understanding / classification / object detection?
3. **Model Name** — Which model? (e.g., SDXL, Flux, SD3, ControlNet, ViT, CLIP, custom fine-tuned, or other)
4. **Output / Input Image Resolution** — What resolution? (e.g., 512×512, 768×768, 1024×1024, or custom)
5. **Inference Steps per Generation** — For generation models only: how many diffusion steps per image? (e.g., 20, 30, 50)
6. **Batch Size** — How many images per request or job?
7. **Custom Fine-Tunes / LoRA** — Are they running a base model or a fine-tuned / LoRA variant?
8. **Quantization / Precision** — FP16, BF16, INT8, or other?
9. **Requests per Second (Peak / Avg)**
10. **Concurrent Jobs** — How many simultaneous generation or inference jobs at peak?
11. **Expected Daily Volume** — Images generated or processed per day / per hour

---

### 8.4 Video Generation — Training / Inference

1. **Use Case Name**
2. **Training or Inference** — Or both?
3. **Model Name / Architecture** — Which model? (e.g., CogVideoX, AnimateDiff, Open-Sora, Wan, HunyuanVideo, custom, or other)
4. **Input Type** — Text-to-video, image-to-video, or video-to-video?
5. **Output Video Resolution** — 480p, 720p, 1080p, or 4K?
6. **Video Duration per Clip** — How many seconds per generated video?
7. **Frame Rate (FPS)** — 24fps, 30fps, or 60fps?
8. **Concurrent Generation Jobs** — How many simultaneous video generation jobs at peak?
9. **Expected Volume** — Videos generated per hour / per day?
10. **Audio Required** — Yes or No?
11. **Training Dataset Size (if training)** — Total hours of video or number of clips in the dataset?
12. **Quantization / Precision** — FP16, BF16, FP8, or other?

---

### 8.5 Text + Video Models

Collect all 11 parameters from **Section 8.1** above, plus the following:

1. **Use Case Type** — Video understanding (QA, captioning, summarization) or text-guided video generation?
2. **Model Name** — Which model? (e.g., Video-LLaMA, InternVideo, TimeChat, custom, or other)
3. **Video Duration per Input** — How long are the input video clips being sent? (in seconds)
4. **Frame Sampling Rate** — Are they processing every frame or sampled frames? (e.g., 1 frame/sec, 2 frames/sec)
5. **Output Type** — What is the expected output? (text response, summary, structured data, captions, or generated video)
6. **Concurrent Text+Video Requests at Peak**

---

### 8.6 Text + Image + Video (Full Multimodal)

Collect all 11 parameters from **Section 8.1** above, plus the following:

1. **Model Name** — Which multimodal model are they planning to use?
2. **Modality Mix** — What percentage of requests will be: text-only / text+image / text+video / all three combined?
3. **Image Resolution per Request**
4. **Number of Images per Request** — Single or multi-image per prompt?
5. **Video Duration per Input** (seconds)
6. **Frame Sampling Rate for Video Input**
7. **Max Context Length per Request** — What is the expected combined context per request? (text tokens + image patches + video frames)
8. **Latency Sensitivity** — Is this real-time / user-facing or batch / async processing?

---

### 8.7 Image + Video Models

1. **Use Case Name**
2. **Use Case Type** — Image-to-video generation, video frame enhancement, or image + video understanding / analysis?
3. **Model Name** — Which model? (e.g., SVD — Stable Video Diffusion, I2VGen-XL, custom, or other)
4. **Input Image Resolution**
5. **Output Video Resolution** — 480p, 720p, 1080p, or other?
6. **Video Duration per Generated Clip** — Seconds per clip?
7. **Frame Rate (FPS)**
8. **Batch Size** — Images or clips processed per job?
9. **Concurrent Jobs** — Simultaneous image-to-video or processing jobs at peak?
10. **Expected Volume** — Clips or videos generated per day?
11. **Quantization / Precision** — FP16, BF16, INT8, or other?
12. **Training or Inference Only?**
