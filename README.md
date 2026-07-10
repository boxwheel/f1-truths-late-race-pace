# F1 late-race personal-fastest-lap experiment

Reproducible analysis for campaign `cp_23a338a3`, testing the frozen C04
hypothesis on the 1996–2024 Ergast/Kaggle Formula 1 export.

## Verdict: RED

The frozen detrimental claim is unsupported. Among 5,614 strictly classified
driver-races in 538 races, the adjusted very-late minus mid-race difference was
**-0.0816 finishing positions** (95% wild race-cluster bootstrap CI -0.3462 to
+0.1837). Positive would mean worse finishing position. The prior expected
+0.5 to +1.5 positions.

Reproduce:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
curl -L -H "Authorization: Bearer $KAGGLE_API_TOKEN" -o data/f1.zip \
  https://www.kaggle.com/api/v1/datasets/download/rohanrao/formula-1-world-championship-1950-2020
unzip -q data/f1.zip -d data/raw
.venv/bin/python analyze.py --data data/raw --archive data/f1.zip --out artifacts
```

Expected archive SHA-256:
`29b6cd6c318be56c9bf16ee53ed5b29a82d412079acf389e64a873a292731f21`.

Important weakening analysis: admitting all numeric finish orders (including
retirements) creates a strong opposite estimate, -2.453 positions. This is a
selection/attrition artifact and is why the registered classified-status rule is
essential. Lap 1 is excluded because a standing-start lap is not a comparable
full flying lap.

