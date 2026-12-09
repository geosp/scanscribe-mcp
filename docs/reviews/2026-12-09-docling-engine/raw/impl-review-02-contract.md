Review of phase 02 (Docling image and GPU check), diff 3effbed2..cfbca84, against R14, R15, R16, D3 and tasks 1.1 to 2.2.

**Verdict:** there are no Blockers. There is one Major: the README's offline instruction. The rest are Nits.

## Promise map

- **D3, `ARG EXTRA=gpu` drives both `uv sync` steps.**
  - Enforced at /home/geo/develop/projects/scanscribe-mcp/Dockerfile:32,36,40.
  - Test: `test_the_default_build_installs_the_gpu_extra` (tests/test_docker_files.py:141-147) fails if the default or either sync step changes.
- **D3, `/cache/huggingface` is created.**
  - Enforced at Dockerfile:47.
  - The test's check is weak; see Nit 1.
- **D3 and R14, the override file.** It sets `EXTRA=docling`, the `scanscribe-mcp:docling` tag, `SCANSCRIBE_MCP_ENGINE=docling`, `HF_HOME=/cache/huggingface`, passes `HF_HUB_OFFLINE` only when set, keeps `/cache` on the `models` volume and keeps the `gpu:0` default.
  - Enforced at docker-compose.docling.yml:10-22, merged with docker-compose.yml:22,37-38.
  - Test: `test_the_docling_override_builds_and_runs_docling` (tests/test_docker_files.py:163-181). It runs the real merged `docker compose config` and checks the unset and set `HF_HUB_OFFLINE` cases and that the Paddle service is unchanged.
  - CI runs on ubuntu-latest, which has Docker, so the `needs_docker` skip should not hide this test there. I did not confirm this from a CI log.
  - The `HF_` prefix is now stripped from the test environment (line 44), so a developer's own HF settings can't leak into the test.
- **R15, offline once cached.**
  - This is a manual check only, as planned. Evidence: docs/demos/2026-12-09-docling-gpu-check/README.md, Observations rows "Offline restart" and "Job 2" (`printenv HF_HUB_OFFLINE` gave 1, and the job succeeded).
  - The compose passthrough itself is covered by the test above.
- **R16, image builds and reads on the GPU.**
  - Manual check. The record names the GPU (RTX 3060 12 GB), driver 610.43.03, the build and the Markdown job's outcome.
  - It satisfies the R16 scenario as written.
- **Task 2.1, README.** README.md:95-108 covers running the image, the driver, pre-fetching the weights, `hf cache rm` and draining jobs before switching. The Major and Nits 2 to 4 below concern this text.
- **Task 2.2, manual check.** The record covers the build, an online Markdown job, an offline job, and a cancel during the first batch. It uses self-made pages from make_pages.py and contains no book text.

## Findings

### Major: "set `HF_HUB_OFFLINE=1` in `.env` and restart" doesn't make the container offline if the reader runs `docker compose restart`

- **Where:** /home/geo/develop/projects/scanscribe-mcp/README.md:106.
- **Concerns:** R15 and task 2.1.
- **Failure scenario:**
  1. An operator adds `HF_HUB_OFFLINE=1` to `.env`.
  2. Following the README, they run `docker compose $DOCLING restart`.
  3. `restart` reuses the existing container and its environment. It doesn't reread `.env` or recreate the container.
  4. The container keeps running without `HF_HUB_OFFLINE`, and it can still download from Hugging Face. The operator believes it is offline.
- **Evidence:** the manual check had to recreate the container to go offline: `HF_HUB_OFFLINE=1 docker compose $DOCLING up -d   # recreated, offline` (demo README, Commands).
- **Fix:** tell the reader to run `docker compose $DOCLING up -d`, which recreates the container.
- **Second unverified path:** the `.env` route itself was never run. The demo passed the value from the shell, and the test passes it through the process environment with `--env-file /dev/null`. A check that runs `docker compose config` with a real env file containing `HF_HUB_OFFLINE=1` would observe it. Existing settings use the same bare-key pattern, so this is probably fine, but it is untested.

### Nits

1. **Weak test for `/cache/huggingface` (D3, task 1.1).** tests/test_docker_files.py:147 checks `"/cache/huggingface" in DOCKERFILE`, but the comment at Dockerfile:45 contains that string too. Deleting the `mkdir` at Dockerfile:47 would not fail the test. The real impact is low, because `/cache` is owned by the scanscribe user and HF creates the folder itself. Matching the `mkdir -p` line instead would fix the test.
2. **README sections from before Docling are not updated (task 2.1).**
   - The `models` volume row at README.md:90 still says it holds only PaddleX's models (`/cache/paddlex`).
   - The settings list at README.md:79-80 omits `HF_HUB_OFFLINE`.
   - README.md:82 says "the model cache … fixed in the image", but `HF_HOME` is set by the compose override, not the image.
   - The `models` volume comment at docker-compose.yml:38 also still names only PaddleX.
   - These drift from docker-compose.docling.yml:19-22.
3. **The README gives no minimum driver number (plan Risks: "README states the minimum").** README.md:103 gives only "a driver that supports CUDA 13.2 or later", not a driver version. This may be acceptable, since it tells the reader how to check with `nvidia-smi`.
4. **Actual deletion of the weights was never run (task 2.1).** The removal command at README.md:107 was run only with `--dry-run`.
5. **The online download by a job was not exercised (R15 and task 2.2, "a first online Markdown job").** The weights were fetched by the `run --rm` pre-fetch, so a job never downloaded them itself. Job 1 was online but already cached. The download path is probably the same as the pre-fetch's (same `HF_HOME`, same user).
6. **Demo wording overstates the offline test (R15).** "with no network allowed" in the demo's Job 2 row overstates what was tested. Only `HF_HUB_OFFLINE=1` was set; network access was not blocked.
7. **The demo says the image's inputs were unchanged since fc41bfc, but README.md changed in 2957bc9.** The Dockerfile copies README.md into the image. The change is harmless, but the claim is not literally complete.
8. **Demo folder name differs from the task.** The folder is `docs/demos/2026-12-09-docling-gpu-check/`, while task 2.2's Verify names `docs/demos/<date>-docling-gpu/README.md`.
9. **Phase table count is stale.** plan.md:256 shows phase 02 at "0/4" tasks, but all four tasks are ticked in phases/02-docker.md:24-30.
10. **The new demo client duplicates the earlier one (task 2.2).** docs/demos/2026-12-09-docling-gpu-check/check_client.py:23-68 repeats the upload, start and poll flow of docs/demos/2026-11-22-docker-gpu-check/check_client.py:24-55, with a different token source (env var instead of `TOKEN_FILE`) and a different upload call (sync `httpx.post` without `raise_for_status`). Demos are meant to be self-contained records, so this is likely acceptable. A failed upload in the new client prints its status code and carries on to `start_ocr_job`.
11. **Reuse.** `compose_config` was extended rather than duplicated (tests/test_docker_files.py:40). No other new function, fixture or module duplicates existing code; the demo scripts sit beside the earlier demos.
