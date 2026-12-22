# Capacity on the board: disk reservations and resource requests (hub 1.160.0)

The board's capacity check (hubstore/board_capacity.py, since 1.156.0) sends a task to a computer only when the CPUs, memory, GPUs and disk
it needs are free there. The December 20 review (docs/orchestration-roadmap.md, reliability items 2 and 3) found two faults, fixed here.

## Disk is reserved like CPUs and memory

Before, the disk check compared each task alone with the free disk a computer last reported: with 20 GB free, two tasks that each need
15 GB both went out in one plan. Now:

- Work handed to a computer holds the disk it asked for until it ends: done, cancelled, sent back, or its lease recovered. Tasks planned
  together count against each other.
- When a task that needs disk starts, the free disk on that computer then is kept (table board_disk_holds). A later reading that is lower
  is taken as disk that running work has already used, so the same gigabytes are not counted twice: what is still held is what the running
  work asked for less the drop since the highest of their starting readings. A reading taken before the work started counts it whole.
- Holds of work that ended are dropped at each plan; there is nothing to put right after a restart, because the holds follow the tasks.
- A free-disk reading counts for two hours. An older one says nothing, and work is not limited by disk there (as for a computer that never
  reported its disk).
- Board, Capacity shows each computer's disk held by running work and the disk still free.

## Resource requests are read strictly

A "Needs:" line in a task's detail (for example `Needs: 4 CPUs, 16 GB memory, GPU, 20 GB disk`) is read whole numbers and all:

- "1.5 CPUs" is 2 CPUs: a part CPU or GPU rounds up, and the preview says so. (Before, it was read as 5.)
- "0 GPUs" and "no GPU" need none. A bare "GPU" needs one. (Before, "0 GPUs" needed one.)
- A negative number, 0 CPUs or 0 GB of memory, or more than a request may name (256 CPUs, 4096 GB of memory, 16 GPUs, 1048576 GB of disk) is
  left out with a reason, and the task keeps its size's needs.
- The board's Add box reads a "Needs:" line back as you type ("The board reads this as 2 CPUs, 0.5 GB memory, 3 GB disk. 1.5 CPUs rounds up
  to 2."); the admin read is `board_needs_preview(detail, size)`. Board, Capacity lists the problems of waiting tasks.

## Setup's reports

- A computer's Setup report (hubstore/setup_found.py) counts for CPUs, memory and GPUs only while it is fresh (a day, as Setup shows it).
- Several keys on one computer (its agents) report the same GPUs: each kind of GPU counts as often as one report has it, not once per key.
