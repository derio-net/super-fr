<!-- fr:journal-schema=8 -->
# Journal: 2027-01-host-compute-memory--host-compute-memory

<!-- fr:journal kind=repro scope=debug id=repro created=2027-01-01T11:02:35+00:00 -->
### repro · repro · test_host_compute fails on Linux when under 15% of the host's memory is free

Queue run 53125657139, job test (3): the step that expects the CPU answer got the memory one. On demand: main's script with /proc/meminfo made to say 14% free fails every time, at an earlier step that starts a second command (`wait-live b 4`).

<!-- fr:journal kind=root-cause scope=debug id=host-memory created=2027-01-01T11:02:44+00:00 -->
### host-memory · root-cause · The scenario replaces the host's memory reading on macOS only

host-compute.sh puts a stub `sysctl` on PATH under Darwin. On Linux fr reads /proc/meminfo, which nothing replaced, so the runner's own free memory decided every step that starts a command while another holds CPUs.
