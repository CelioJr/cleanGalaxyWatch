# Galaxy Watch Optimization

Shared vocabulary for evaluating changes that improve Galaxy Watch use during workouts while preserving the capabilities that need to keep working.

## Terms

**Optimization**:
A change evaluated by battery life and workout responsiveness while preserving **essential functions**.

**Workout**:
An exercise session recorded on the watch with activity data and, when applicable, heart rate and GPS.

**Essential functions**:
Capabilities that must remain available after an **optimization**: workout recording in Samsung Health, heart rate, GPS, phone sync, notifications, calls, and watch updates.

**Reference workout**:
A 30-minute Samsung Health session with heart rate and GPS, used to compare the watch before and after an **optimization**.

**Reference-workout measurement**:
A private record of one reference workout's duration, conditions, starting and ending battery level, observed responsiveness, and **essential function** checks. A comparison requires two measurements before and two after an optimization.

**Configuration snapshot**:
A record of the package and settings state that the project may change on the **target watch**, captured before the first change.
_Avoid_: full backup

**Rollback**:
Restoring changes recorded by the project from a **configuration snapshot**, while respecting later changes made outside the project.

**Target watch**:
The Galaxy Watch 4 used to validate the first version of the **optimization** and **rollback**.

**Deactivation candidate**:
A **target watch** package associated with a function the user marked dispensable and proposed for an **optimization**; it becomes a change only after explicit approval.

**Application group**:
A set of **deactivation candidates** that the user reviews and approves as one stage; a failure stops the stage and the journal retains the result for each package.

**Dispensable function**:
A **target watch** capability that the user said they do not need to keep, distinct from **essential functions**.

**Validated profile**:
A set of approved and tested **deactivation candidates** for a specific **target watch** variant and system version, with all **essential functions** passing and measurable improvement in battery drain or responsiveness without a regression in the other measure.
