# Demo plan (10 minutes)

The assignment asks for: (1) a live pull request through CI, the evaluation gate and an Argo CD sync,
(2) a fault injected and diagnosed live from traces and dashboards, (3) questions to every member.

**The problem:** CI takes about 10–15 minutes (the golden set runs a real LLM) and runs again on `main` after a
merge. One pull request cannot go from "opened" to "deployed" inside a 10-minute demo. So we prepare three PRs, and
each one shows a different part of the same pipeline **live**:

| PR | State when the demo starts | What it shows live |
|---|---|---|
| **A** `demo/waiting-text` | branch pushed, PR **not opened** | opening a PR starts CI; Merge is blocked until the checks pass |
| **B** `demo/subtitle` | open, approved, **all checks green** | the evaluation gate result, then a real merge |
| **C** `demo/deploy` | open, approved, **all checks green** | the deploy commit reaches `main` and Argo CD syncs it |

Say this openly in the demo: B and C ran the same CI earlier, and we show their finished runs.

## The day before (allow about 1.5 hours, mostly waiting for CI)

Cluster:

- [ ] `.\scripts\bootstrap-minikube.ps1` already done; all Argo CD apps **Synced / Healthy**.
- [ ] The LLM pod is **Ready** (model already downloaded, so a restart is fast).
- [ ] The branch ruleset is active ([EVALUATION.md](EVALUATION.md#make-the-gate-block-the-merge-github-setup-once)), with "up to date before merging" **off**.

Pull requests, in this order:

- [ ] **1. A visible change.** Merge the ECG change below in a normal PR. Wait for CI on `main` and its `deploy: sha-…` commit. Argo CD deploys the new image, so it is already downloaded in minikube.
- [ ] **2. Go back to the old version.** PR `demo/hold-back`: in `k8s/agent/kustomization.yaml`, set `newTag` to the previous tag. Squash-merge it with `[skip ci]` in the title. The cluster now runs the old agent.
- [ ] **3. Prepare PR C.** Branch `demo/deploy` from the new `main`: `git revert` the hold-back commit, so `newTag` is the new tag again. Open the PR, wait for green, get the approval. **Do not merge.**
- [ ] **4. Prepare PR B.** Branch `demo/subtitle`: change the subtitle text in `agent/app/static/index.html`. Open the PR, wait for green, get the approval. **Do not merge.**
- [ ] **5. Prepare PR A.** Branch `demo/waiting-text`: change the "Thinking…" text in the same file. Push the branch, but **do not open the PR**.

Last checks:

- [ ] Do not merge anything else to `main` before the demo.
- [ ] `.\scripts\port-forward.ps1` works; open tabs: chat, Grafana dashboard, Jaeger, Argo CD, PR B, PR C, the "open a pull request" page of A, GitHub Actions.
- [ ] Run `python scripts/traffic.py --count 30` once so the dashboard has data.
- [ ] Record the backup videos (see "Backup plan").
- [ ] **Just before the demo:** send one patient message. The first answer after a start takes over a minute, the next ones 20–30 seconds.
- [ ] The rehearsed faults stay in the 30-day SLO panels (availability goes red). That is correct; say so if asked.
- [ ] Rehearse once with a timer. Do not merge B and C in the rehearsal.

## Timeline

| Time | Who | What to show |
|---|---|---|
| 0:00–0:45 | Member 1 | Problem and architecture (docs/architecture.md diagram): Part 1 model became a tool of an LLM agent, all inside minikube. |
| 0:45–1:45 | Member 3 | **Open PR A live.** CI starts: the two `test` jobs run, `eval` waits for them, and Merge is blocked by the required checks. "This takes 10–15 minutes, so here is one that already finished." |
| 1:45–2:45 | Member 3 | **PR B, already green:** five green checks and the golden-set table in the `eval` job summary. **Merge it live.** CI starts again on `main`; its deploy commit comes after the demo. |
| 2:45–4:00 | Member 4 | **PR C, the deploy commit:** show the one-line `newTag` diff, squash-merge it with `[skip ci]` in the title. In Argo CD open app `agent` and press **Refresh** (it checks Git only every few minutes). It syncs, and the new pods replace the old ones. |
| 4:00–5:45 | Member 2 | Chat page (new version): the English example patient, whose answer now lists the abnormal ECG. While it runs, explain the router and the tool. Then the prompt injection (blocked at once) and one question with a lowercase name ("my name is omar haddad, what does thal mean?": PII removed). Point at the trace id. |
| 5:45–6:30 | Member 4 | Jaeger: the trace of the English patient. Show `llm.chat` (tokens), `tool.predict_heart_risk`, and the risk-api spans inside the same trace. |
| 6:30–8:45 | Member 4 + 5 | **Fault injection**: `.\scripts\inject-fault.ps1 -Fault risk-api-down`, run `python scripts/traffic.py --patients --pause 1`. Diagnose live: Grafana errors rise, "Tool calls" shows `error`, alert `RiskApiDown` fires after about a minute, Jaeger shows the red `tool.predict_heart_risk` span ("connection refused"). Fix: `-Restore`; Argo CD heals it. |
| 8:45–9:15 | Member 5 + 1 | Member 5: FinOps result (before/after table: −25% cost per chat). Member 1: the model choice (memo table). |
| 9:15–10:00 | All | Back to PR A for a few seconds: tests green, golden set running. Then questions. |

An LLM answer takes 20–30 seconds in minikube on a laptop CPU, so show at most two of them and talk while they run. If you are
late, skip the PII question first, then the Jaeger step (the fault injection shows a trace too).

## The changes for the PRs

Step 1, the visible change: also list an abnormal resting ECG among the "values to discuss with the doctor".

```powershell
git checkout main; git pull
git checkout -b demo/ecg-in-answer
# in agent/app/agent.py, add to NOTABLE (two lines, ruff allows 100 characters per line):
#   ("resting_ecg", lambda v: v in (1, 2), "abnormal resting ECG",
#    "تخطيط قلب غير طبيعي أثناء الراحة"),
git commit -am "feat(agent): mention an abnormal resting ECG in the answer"
git push -u origin demo/ecg-in-answer
# open the PR, wait for green, merge
```

Steps 2 and 3, the deploy commit:

```powershell
git checkout main; git pull
git log -p --oneline -3 -- k8s/agent/kustomization.yaml    # shows the previous and the new tag
git checkout -b demo/hold-back
# set newTag in k8s/agent/kustomization.yaml to the PREVIOUS tag
git commit -am "demo: run the previous agent version"
git push -u origin demo/hold-back
# open the PR, wait for green, squash-merge with [skip ci] in the title, then:
git checkout main; git pull
git checkout -b demo/deploy
git revert --no-edit HEAD
git commit --amend -m "deploy: agent with the ECG note"   # no [skip ci] here: this PR needs its checks
git push -u origin demo/deploy
```

`[skip ci]` belongs only in the **merge title** of hold-back and C. In a branch commit it would skip the PR's
checks, and the PR could never be merged.

## Backup plan

| If this happens | Do this |
|---|---|
| PR A does not start CI (GitHub Actions is slow) | Show the finished run of PR B: same workflow, same jobs. |
| PR B or C is red on demo day | Do not merge it. Show that Merge is blocked: the gate works. Use the video for the rest. |
| Argo CD does not sync after **Refresh** | Press **Sync** by hand. If it still fails, show the video and the app's "History and rollback" page. |
| GitHub or the network is down | Play the videos of A, B and C. The chat, Grafana, Jaeger and the fault injection run on the laptop. `inject-fault.ps1 -Restore` needs GitHub, so repair by hand: `kubectl -n heart-risk scale deployment/heart-risk-api --replicas=2`. |
| The cluster is broken | Before the demo: `.\scripts\deploy-local-minikube.ps1` (no GitHub needed, but no Argo CD). During the demo: the video. |
| The LLM is too slow or down | Show a chat from the video and its trace. If it is down, diagnose it live as the fault. |
| The laptop fails | A second laptop with the videos and the logged-in GitHub page. |

Record these the day before: (1) a PR going through CI, (2) a merge and the Argo CD sync, (3) the fault
injection, (4) one chat in English and one in Arabic.

**If someone asks to see a PR being refused:** prepare a fourth PR that removes `"ignore_instructions"` from
`INJECTION_PATTERNS`. The unit tests fail, `eval` and `build` do not run, and Merge stays blocked. Close it afterwards.

## Other faults you can show

| Fault | Command | What you will see |
|---|---|---|
| LLM down | `.\scripts\inject-fault.ps1 -Fault llm-down` | red `llm.chat` spans, "LLM calls by status" = error, burn-rate alert |
| Data drift | `.\scripts\inject-fault.ps1 -Fault drift` | PSI lines for age, cholesterol, blood pressure jump over 0.25, `InputFeatureDrift` after 5 min, high-risk share goes up |

Always finish with `.\scripts\inject-fault.ps1 -Restore`.
