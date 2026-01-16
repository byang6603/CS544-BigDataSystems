# Model Comparison

### Q1. What did the one-shot code generation cost for each model?

* Pro: $0.02
* Flash: $0.0044
* Lite: $0.00051

### Q2. Which model did you choose?  (pro, flash, or lite)?

I chose the flash version.

### Q3. What was one thing that was better about version you chose, compared to the other two?

I chose flash because it has better thread security with work_queue.join() and task_done(). This approach is more robust than both pro's and lite's version where they both use work_queue.get_nowait() which can potentially cause a premature exit. 
