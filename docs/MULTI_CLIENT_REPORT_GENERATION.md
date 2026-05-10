# Multi-Client Report Generation

Each client must have its own Essentials JSON and its own output folder. The selected JSON controls the company name, industry, services, contacts, critical processes, applications, equipment, suppliers, RTOs, RPOs, backups, and redundancy evidence used in the report.

## Generate A Report For Another Client

1. Create folder:

```text
data/clients/client_002/
```

2. Add:

```text
data/clients/client_002/essentials.json
```

3. Run:

```bash
python -m backend.run_generate_report --client-json data/clients/client_002/essentials.json --output-dir output/client_002
```

4. Output:

```text
output/client_002/insuracast_evidence_package.docx
output/client_002/scoring_dashboard.html
```

## Important Rule

Do not reuse one output folder for multiple clients. Use a separate folder for each run:

```text
output/client_001/
output/client_002/
output/client_003/
```

Client A JSON generates Client A report. Client B JSON generates Client B report. The pipeline does not hardcode one sample company.
