# Presentation materials — December 10, 2026

**Use the concise five-slide version:** [speaking notes](five-slides/SPEAKING_NOTES.md), [five-slide preview](five-slides/five-slide-visuals.pdf), and [complete package](five-slides/five-slide-materials.zip). The seven-figure materials below are the earlier expanded reference version.

Start with [PRESENTATION_NOTES.md](PRESENTATION_NOTES.md): a proposed 10-minute running order, speaking cues, exact live-demo commands, individual questions and submission reminders.

Use [visuals-overview.png](visuals-overview.png) to browse the seven new figures or [visuals-preview.pdf](visuals-preview.pdf) to review one per page. Insert individual PNGs from [images/](images/) into your own PowerPoint; matching SVGs are included for vector resizing. There is no `.pptx` file.

The complete downloadable package is `flight-booking-presentation-materials.zip`. It includes seven 2560 × 1440 PNGs, seven SVGs, three existing UI screenshots, the figure preview, notes, actual query plans, source measurements, the generator and a checksum manifest.

Figures cover architecture, booking API sequence, last-seat locking, catalog scale results, the latest Project 2/3 comparison, recovery results and query-plan evidence. Recorded failures and limitations are retained: Test 2 timed out on both versions; two-node searches were slower; latest P3 Test 5 had one search timeout despite a matching audit.

These materials use remote `Project-3` at `51d131e`, reviewed December 9. They do not update the original local application checkout. Confirm your local application version before rehearsing the commands. Existing UI screenshots were copied unchanged, not newly captured against the latest revision.

The Canvas presentation page's exact required-slides list was not provided. Check it before finalizing slides. The supplied rubric requires 8–12 minutes, participation and live UI/recovery demonstrations. The supplied assignment also requires a shared short paper for COMP40340; COMP6340 has the additional 5–8 page requirement.

Rebuild from a current integrated checkout containing the archived results:

```powershell
uv run --no-project --with matplotlib --with pillow python docs/presentation/build_assets.py
```

For the separate review clone used in this workspace, add `--source data/review-project3-20261209`. Rebuilding figures does not start, reset or fail over an airline.
