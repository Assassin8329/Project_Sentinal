# Rakesh: Frontend, UX, Accessibility, Reports

Role: Frontend lead. Dashboard design owner. Demo video lead (proposed).
Owns: frontend/, frontend/src/components, pages, services, App.jsx.

## Design rules (from design direction)
- Quiet, precise, operational. No emojis, glow, glass, or gradients.
- One font family, two weights. Flat surfaces, 1px borders.
- One accent color. Red and amber for status only.
- Left rail navigation. Dense main area. Status at top.
- Incidents as a table. Timelines read top to bottom.
- Transitions under 200ms, ease-out. Respect reduced motion.
- Live data only. Empty states explain what is missing and why.
- Plain labels: "Restart api-service," not "Quick Fix!"
- UTC timestamps with local toggle. Tabular figures.
- WCAG AA contrast. Full keyboard use. Light and dark mode.

## Week 1 (shared setup)
- Set up React + Tailwind project in frontend/.
- Set up component structure and routing.
- Agree on API client layer in frontend/src/services.

## Week 2 (lead: frontend dashboard)
Build pages with mock data first:
- Overview: infrastructure health summary.
- Monitoring: live CPU, memory, network.
- Predictive AI: failure risk, time horizon, evidence.
- Incidents: active and historical table.
- AI Analysis: root cause, confidence, uncertainty notes.
- Recovery: recommended and executed actions, approval button, verification status.
- Reports: performance and reliability metrics.
Use sample data, clearly labelled, and remove it by Week 9.

## Week 3 (support backend)
- Review endpoints against page needs. Report gaps to Shri.

## Week 4 to 6 (support Subish)
- Connect Monitoring page to live metrics.
- Predictive AI page: show risk as a range with time horizon. Never show "will fail."
- Anomaly markers on charts. Show confidence beside each score.

## Week 7 to 8 (support Prem)
- AI Analysis page: show hypotheses, evidence links, uncertainty notes.
- Recovery page: approve and reject buttons with clear labels.
- Show "requested by" and "approved by" on each action.

## Week 9 (integration, lead frontend)
- Replace all sample data with live API calls.
- Handle loading, error, and empty states on every page.
- Verify no API keys in frontend bundle.

## Week 10 (testing and report)
- Accessibility audit: contrast, keyboard, alt text, reduced motion.
- Cross-check UI labels against the legal checklist (items 9 to 13, 15, 16, 17).
- Produce the demo video script and record the screen walkthrough.
- Write the frontend section of the architecture document.

## Legal and compliance tasks
- Site accessibility: WCAG basics (item 9).
- Image alt text for charts and status icons (item 10).
- Color contrast 4.5:1 for status colors (item 11).
- Keyboard-friendly forms (item 12).
- Clear button labels (item 13).
- No invented testimonials or user numbers (item 14).
- No absolute claims in UI copy (item 15).
- Business details in footer (item 16).
- Licensed icons and assets only (item 17).

## Deliverables
- Working React dashboard with all 7 pages.
- Live data integration.
- Accessibility audit report.
- Demo video.
- Frontend architecture section.

## Done means
- Every page works with live backend data.
- Keyboard-only walkthrough completes the demo.
- No sample data visible in the final build.
- Contrast and alt text checks pass.
