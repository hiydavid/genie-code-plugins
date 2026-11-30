"""Offline unit tests for skills/databricks-architecture-plan/scripts/ref_arch_lookup.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError

SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent / "scripts" / "ref_arch_lookup.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("ref_arch_lookup", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["ref_arch_lookup"] = module
    spec.loader.exec_module(module)
    return module


ral = _load_module()


RETAIL_YAML = """\
name: Retail & CPG
description: End-to-end lakehouse blueprint for omnichannel retail, POS, and consumer packaged goods.
sources:
  - name: SAP S/4HANA
    id: sap_s4hana
    category: ERP
    core: true
    connector: sap_erp
    data_out:
      batch:
        volume: "80 GB/day"
        interval: "hourly"
        format: "Parquet"
      stream:
        volume: "2k events/sec"
        interval: "near-real-time"
  - name: Point of Sale (POS)
    id: pos_events
    category: Store Operations
    core: true
    data_out:
      stream:
        volume: "15k events/sec"
        interval: "real-time"
        format: "JSON"
  - name: Salesforce Commerce Cloud
    id: sfcc
    category: E-Commerce
    core: false
    connector: salesforce
    data_out:
      batch:
        volume: "12 GB/day"
        interval: "15 min"
cloud_integrations:
  aws:
    - name: Amazon S3
      category: Object Storage
      description: Landing zone and Unity Catalog external locations.
    - name: Amazon Kinesis
      category: Streaming
      description: Real-time POS event ingestion.
  azure:
    - name: Azure Data Lake Storage Gen2
      category: Object Storage
      description: Landing zone and Unity Catalog external locations.
    - name: Azure Event Hubs
      category: Streaming
      description: Real-time POS event ingestion.
  gcp:
    - name: Google Cloud Storage
      category: Object Storage
      description: Landing zone and Unity Catalog external locations.
pipelines:
  - name: POS Streaming Ingestion
    category: streaming
    components:
      - Lakeflow Spark Declarative Pipelines
      - Auto Loader
    description: Ingest POS JSON events continuously into Bronze and deduplicate into Silver.
  - name: ERP Incremental CDC
    category: batch
    components:
      - Lakeflow Connect
      - Databricks Workflows
    description: Incremental SAP table replication into Bronze Delta tables.
medallion:
  Bronze:
    description: Raw immutable POS events, ERP extracts, and e-commerce clickstream.
    tables:
      - bronze_pos_transactions
      - bronze_sap_orders
  Silver:
    description: Conformed customer, SKU, store, and order entities with data quality expectations.
    tables:
      - silver_orders
      - silver_inventory_positions
    transformations:
      - Deduplication
      - SCD Type 2
  Gold:
    description: Curated retail KPIs, Metric Views, and ML feature tables.
    tables:
      - gold_daily_store_sales
      - gold_demand_forecast_features
consumers:
  - name: Merchandising AI/BI Dashboards
    category: BI
    core: true
    components:
      - AI/BI Dashboards
      - Metric Views
    description: Store margin, sell-through, and stockout dashboards.
  - name: Store Operations Genie Space
    category: Conversational Analytics
    components:
      - Genie Spaces
    description: Natural-language analytics for regional managers.
agent_usecases:
  - name: Autonomous Stockout Triage Agent
    problem: Regional planners detect store stockouts too late to rebalance inventory.
    components:
      - Genie Spaces
      - Mosaic AI Agent Framework
      - Unity Catalog
    kpis:
      - On-shelf availability +3.5%
      - Lost sales reduction -18%
    sample_questions:
      - "Which Midwest stores have less than 2 days of cover on top 50 SKUs?"
      - "What promo events explain the stockout spike in region 4?"
citation_index:
  "1":
    title: "NRF Retail Data Standards"
    url: "https://example.org/nrf-standards"
    source: "NRF"
"""

SUPPLY_CHAIN_YAML = """\
name: Supply Chain & Logistics
description: Real-time control tower for inventory visibility, shipment tracking, and fulfillment optimization.
sources:
  - name: Manhattan WMS
    id: wms
    category: Warehouse Management
    core: true
    data_out:
      batch:
        volume: "25 GB/day"
        interval: "30 min"
  - name: Fleet Telematics
    id: telematics
    category: IoT & Logistics
    core: false
    data_out:
      stream:
        volume: "50k msg/sec"
        interval: "real-time"
cloud_integrations:
  aws:
    - name: Amazon MSK
      category: Streaming
  azure:
    - name: Azure IoT Hub
      category: IoT
pipelines:
  - name: Control Tower Stream
    category: streaming
    components:
      - Lakeflow Spark Declarative Pipelines
medallion:
  Bronze:
    description: Raw WMS extracts and GPS pings.
  Silver:
    description: Unified shipments, routes, and warehouse inventory.
  Gold:
    description: OTIF metrics and carrier SLA scorecards.
consumers:
  - name: Control Tower App
    category: Operational Apps
    components:
      - Databricks Apps
agent_usecases:
  - name: Disruption Rerouting Copilot
    problem: Port delays require rapid carrier re-allocation across distribution centers.
    components:
      - Mosaic AI Agent Framework
      - Databricks Apps
    kpis:
      - OTIF improvement +4%
    sample_questions:
      - "Which delayed containers threaten next-week store promotions?"
citation_index:
  - id: "1"
    title: "GS1 EPCIS Supply Chain Standard"
    url: "https://example.org/gs1-epcis"
"""


def _write_fixture_tree(
    root: Path,
    *,
    include_aliases: bool = True,
    include_links: bool = True,
) -> None:
    (root / "architectures").mkdir(parents=True, exist_ok=True)
    (root / "resources").mkdir(parents=True, exist_ok=True)

    manifest = [
        {"id": "retail_cpg", "label": "Retail & CPG", "built": True},
        {"id": "supply_chain", "label": "Supply Chain & Logistics", "built": True},
        {"id": "healthcare_provider", "label": "Healthcare Provider", "built": True},
        {"id": "banking_capital_markets", "label": "Banking & Capital Markets", "built": False},
    ]
    (root / "architectures" / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (root / "architectures" / "retail_cpg.yaml").write_text(RETAIL_YAML, encoding="utf-8")
    (root / "architectures" / "supply_chain.yaml").write_text(
        SUPPLY_CHAIN_YAML, encoding="utf-8"
    )

    if include_aliases:
        aliases = {
            "retail_cpg": ["ecommerce", "grocery", "omnichannel", "merchandising"],
            "supply_chain": ["logistics", "warehouse", "fulfillment", "control tower"],
            "healthcare_provider": ["hospital", "ehr", "fhir", "clinical"],
        }
        (root / "resources" / "aliases.json").write_text(
            json.dumps(aliases, indent=2), encoding="utf-8"
        )

    connectors = [
        {
            "id": "sap_erp",
            "name": "Lakeflow Connect for SAP",
            "type": "Enterprise ERP",
            "stage": "Public Preview",
            "aliases": ["sap", "sap s/4hana"],
            "url": "https://docs.databricks.com/en/ingestion/lakeflow-connect/sap.html",
        },
        {
            "id": "salesforce",
            "name": "Lakeflow Connect for Salesforce",
            "type": "SaaS",
            "stage": "GA",
            "aliases": ["salesforce", "sfcc"],
            "url": "https://docs.databricks.com/en/ingestion/lakeflow-connect/salesforce.html",
        },
    ]
    (root / "resources" / "connectors.json").write_text(
        json.dumps(connectors, indent=2), encoding="utf-8"
    )

    accelerators = [
        {
            "name": "Fine-Grained Demand Forecasting",
            "industries": ["retail_cpg", "supply_chain"],
            "url": "https://www.databricks.com/solutions/accelerators/demand-forecasting",
            "description": "Hierarchical SKU-store demand forecasting at scale.",
            "tags": ["forecasting", "ml"],
        },
        {
            "name": "Digital Twin Supply Chain",
            "industries": ["supply_chain"],
            "url": "https://www.databricks.com/solutions/accelerators/supply-chain-digital-twin",
            "description": "End-to-end inventory and routing simulation.",
        },
        {
            "name": "Clinical Patient Risk Stratification",
            "industries": ["healthcare_provider"],
            "url": "https://www.databricks.com/solutions/accelerators/patient-risk",
            "description": "FHIR-based risk modeling.",
        },
    ]
    (root / "resources" / "accelerators.json").write_text(
        json.dumps(accelerators, indent=2), encoding="utf-8"
    )

    stages = [
        {
            "feature": "Unity Catalog",
            "clouds": {"aws": "GA", "azure": "GA", "gcp": "GA"},
        },
        {
            "feature": "Lakeflow Connect",
            "clouds": {"aws": "GA", "azure": "GA", "gcp": "Public Preview"},
            "notes": "Connector-specific GA varies.",
        },
        {
            "feature": "Metric Views",
            "clouds": {"aws": "Public Preview", "azure": "Public Preview", "gcp": "Beta"},
            "notes": "Governed semantic layer metrics.",
        },
        {
            "feature": "Genie Spaces",
            "clouds": {"aws": "GA", "azure": "GA", "gcp": "Public Preview"},
        },
    ]
    (root / "resources" / "stages.json").write_text(
        json.dumps(stages, indent=2), encoding="utf-8"
    )

    platform_docs = {
        "Unity Catalog": {
            "aws": "https://docs.databricks.com/aws/en/data-governance/unity-catalog/",
            "azure": "https://learn.microsoft.com/en-us/azure/databricks/data-governance/unity-catalog/",
            "gcp": "https://docs.gcp.databricks.com/en/data-governance/unity-catalog/",
        },
        "Lakeflow Connect": {
            "aws": "https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/",
            "azure": "https://learn.microsoft.com/en-us/azure/databricks/ingestion/lakeflow-connect/",
            "gcp": "https://docs.gcp.databricks.com/en/ingestion/lakeflow-connect/",
        },
        "Genie Spaces": {
            "aws": "https://docs.databricks.com/aws/en/genie/",
            "azure": "https://learn.microsoft.com/en-us/azure/databricks/genie/",
        },
    }
    (root / "resources" / "platform_docs.json").write_text(
        json.dumps(platform_docs, indent=2), encoding="utf-8"
    )

    regions = {
        "aws": {
            "us-east-1": {
                "name": "US East (N. Virginia)",
                "features": {
                    "Unity Catalog": "GA",
                    "Lakeflow Connect": "GA",
                    "Genie Spaces": "GA",
                    "Metric Views": "Public Preview",
                    "Dedicated Sovereign HSM": False,
                },
            },
            "eu-central-1": {
                "name": "Europe (Frankfurt)",
                "features": {
                    "Unity Catalog": "GA",
                    "Genie Spaces": "Public Preview",
                },
            },
        },
        "azure": {
            "eastus": {
                "name": "East US",
                "features": {
                    "Unity Catalog": True,
                    "Lakeflow Connect": True,
                    "Genie Spaces": True,
                },
            }
        },
    }
    (root / "resources" / "regions.json").write_text(
        json.dumps(regions, indent=2), encoding="utf-8"
    )

    if include_links:
        links = {
            "Auto Loader": {
                "aws": "https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/",
                "azure": "https://learn.microsoft.com/en-us/azure/databricks/ingestion/cloud-object-storage/auto-loader/",
                "gcp": "https://docs.gcp.databricks.com/en/ingestion/cloud-object-storage/auto-loader/",
            },
            "Lakeflow Spark Declarative Pipelines": {
                "aws": "https://docs.databricks.com/aws/en/dlt/",
                "azure": "https://learn.microsoft.com/en-us/azure/databricks/dlt/",
                "gcp": "https://docs.gcp.databricks.com/en/dlt/",
            },
            "Databricks Workflows": {
                "aws": "https://docs.databricks.com/aws/en/jobs/",
                "azure": "https://learn.microsoft.com/en-us/azure/databricks/jobs/",
            },
            "Metric Views": "https://docs.databricks.com/{cloud}/en/metric-views/index.html",
            "AI/BI Dashboards": "https://docs.databricks.com/en/dashboards/index.html",
            "sap_erp": "https://docs.databricks.com/en/ingestion/lakeflow-connect/sap.html",
            "Unity Catalog": {
                "aws": "https://docs.databricks.com/aws/en/data-governance/unity-catalog",
                "azure": "https://learn.microsoft.com/en-us/azure/databricks/data-governance/unity-catalog",
                "gcp": "https://docs.gcp.databricks.com/en/data-governance/unity-catalog",
            },
            "Mosaic AI Agent Framework": "https://docs.databricks.com/aws/en/generative-ai/agent-framework/",
            "SAP S/4HANA": "https://help.sap.com/docs/SAP_S4HANA_CLOUD",
            "Amazon S3": "https://aws.amazon.com/s3/",
            "Azure Event Hubs": "https://learn.microsoft.com/en-us/azure/event-hubs/",
            "Vector Search": {
                "aws": "https://docs.databricks.com/aws/en/generative-ai/vector-search.html",
                "azure": "https://learn.microsoft.com/en-us/azure/databricks/generative-ai/vector-search",
                "gcp": "https://docs.gcp.databricks.com/en/generative-ai/vector-search.html",
            },
        }
        (root / "resources" / "links.json").write_text(
            json.dumps(links, indent=2), encoding="utf-8"
        )


class TestRefArchLookup(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.fixture_dir = Path(self._tmp.name)
        _write_fixture_tree(self.fixture_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_list_json_and_markdown(self) -> None:
        code, out = ral.run_cli(["--list", "--local-dir", str(self.fixture_dir)])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertEqual(data["mode"], "list")
        self.assertEqual(data["total"], 4)
        self.assertEqual(data["built_count"], 3)
        self.assertEqual(
            [row["id"] for row in data["industries"]],
            ["retail_cpg", "supply_chain", "healthcare_provider", "banking_capital_markets"],
        )

        code_md, out_md = ral.run_cli(
            ["--list", "--format", "markdown", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_md, 0)
        self.assertIn("| `retail_cpg` | Retail & CPG | yes |", out_md)
        self.assertIn("| `banking_capital_markets` | Banking & Capital Markets | no |", out_md)

    def test_search_with_aliases_and_top(self) -> None:
        code, out = ral.run_cli(
            ["--search", "omnichannel grocery", "--top", "2", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertTrue(data["aliases_loaded"])
        self.assertEqual(data["best_match"]["id"], "retail_cpg")
        self.assertLessEqual(len(data["matches"]), 2)

        # Deterministic markdown rendering
        code_md, out_md = ral.run_cli(
            [
                "--search",
                "control tower fulfillment",
                "--format",
                "markdown",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code_md, 0)
        self.assertIn("`supply_chain`", out_md)

    def test_search_without_aliases_file(self) -> None:
        (self.fixture_dir / "resources" / "aliases.json").unlink()
        code, out = ral.run_cli(
            ["--search", "healthcare", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertFalse(data["aliases_loaded"])
        self.assertEqual(data["best_match"]["id"], "healthcare_provider")

    def test_single_industry_summary_and_no_regions_fetch_without_flag(self) -> None:
        # Corrupt regions.json intentionally to prove it is NOT read unless --region is passed!
        (self.fixture_dir / "resources" / "regions.json").write_text(
            "{INVALID JSON", encoding="utf-8"
        )
        code, out = ral.run_cli(
            [
                "--industry",
                "retail_cpg",
                "--cloud",
                "azure",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertEqual(data["cloud"], "azure")
        self.assertIsNone(data["region"])
        self.assertEqual(len(data["industries"]), 1)

        board = data["industries"][0]
        self.assertEqual(board["industry"]["id"], "retail_cpg")
        self.assertEqual(board["industry"]["name"], "Retail & CPG")
        self.assertEqual(
            board["viewer_url"],
            f"{ral.DEFAULT_BASE_URL}/index.html?industry=retail_cpg&cloud=azure",
        )

        # Sources grouped, core tiles highlighted, data_out & matched connectors present
        sources = board["sources"]
        self.assertEqual(sources["total_count"], 3)
        self.assertEqual(sources["core_count"], 2)
        self.assertIn("SAP S/4HANA", sources["core_tiles"])
        self.assertIn("Point of Sale (POS)", sources["core_tiles"])
        conn_ids = {c["id"] for c in sources["matched_connectors"]}
        self.assertEqual(conn_ids, {"sap_erp", "salesforce"})

        # Cloud integrations filtered for Azure
        ci = board["cloud_integrations"]
        self.assertEqual(ci["cloud"], "azure")
        ci_names = {item["name"] for item in ci["items"]}
        self.assertIn("Azure Data Lake Storage Gen2", ci_names)
        self.assertNotIn("Amazon S3", ci_names)

        # Medallion layers
        self.assertEqual(set(board["medallion"].keys()), {"Bronze", "Silver", "Gold"})

        # Agent use cases
        self.assertEqual(len(board["agent_usecases"]), 1)
        uc = board["agent_usecases"][0]
        self.assertEqual(uc["name"], "Autonomous Stockout Triage Agent")
        self.assertIn("problem", uc)
        self.assertIn("Genie Spaces", uc["components"])
        self.assertEqual(len(uc["kpis"]), 2)
        self.assertEqual(len(uc["sample_questions"]), 2)

        # Accelerators matched for retail_cpg only
        acc_names = [a["name"] for a in board["accelerators"]]
        self.assertEqual(acc_names, ["Fine-Grained Demand Forecasting"])

        # Maturity & region (regions.json was skipped)
        mr = board["maturity_and_region"]
        self.assertFalse(mr["region"]["requested"])
        non_ga_features = {f["feature"] for f in mr["stages"]["non_ga_flags"]}
        self.assertIn("Metric Views", non_ga_features)

        # Citations + Azure platform docs
        cits = board["citations"]
        self.assertEqual(len(cits["citation_index"]), 1)
        self.assertEqual(cits["citation_index"][0]["title"], "NRF Retail Data Standards")
        doc_urls = [d["url"] for d in cits["platform_docs"]]
        self.assertTrue(all("learn.microsoft.com" in u for u in doc_urls))

    def test_two_adjacent_industries_comma_and_repeated_and_markdown(self) -> None:
        code1, out1 = ral.run_cli(
            [
                "--industry",
                "retail_cpg,supply_chain",
                "--cloud",
                "aws",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code1, 0)
        data1 = json.loads(out1)
        self.assertEqual(
            [b["industry"]["id"] for b in data1["industries"]],
            ["retail_cpg", "supply_chain"],
        )

        code2, out2 = ral.run_cli(
            [
                "--industry",
                "retail_cpg",
                "--industry",
                "supply_chain",
                "--format",
                "markdown",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code2, 0)
        self.assertIn("# Retail & CPG (`retail_cpg`)", out2)
        self.assertIn("# Supply Chain & Logistics (`supply_chain`)", out2)
        self.assertIn("Autonomous Stockout Triage Agent", out2)
        self.assertIn("Disruption Rerouting Copilot", out2)
        self.assertIn("Fine-Grained Demand Forecasting", out2)

    def test_more_than_two_industries_rejected(self) -> None:
        with self.assertRaises(ral.RefArchLookupError) as ctx:
            ral.run_cli(
                [
                    "--industry",
                    "retail_cpg,supply_chain,healthcare_provider",
                    "--local-dir",
                    str(self.fixture_dir),
                ]
            )
        self.assertEqual(ctx.exception.code, "too_many_industries")
        self.assertNotEqual(ctx.exception.exit_code, 0)

    def test_region_lookup_matched_and_unmatched(self) -> None:
        code, out = ral.run_cli(
            [
                "--industry",
                "retail_cpg",
                "--cloud",
                "aws",
                "--region",
                "us-east-1",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        reg = data["industries"][0]["maturity_and_region"]["region"]
        self.assertTrue(reg["requested"])
        self.assertTrue(reg["matched"])
        self.assertEqual(reg["matched_region"], "us-east-1")
        self.assertEqual(reg["available_count"], 3)
        self.assertEqual(reg["unavailable_count"], 1)
        self.assertIn("Metric Views", reg["preview_or_limited"])

        # Unmatched region returns suggestions
        code2, out2 = ral.run_cli(
            [
                "--industry",
                "retail_cpg",
                "--cloud",
                "aws",
                "--region",
                "us-east-99",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code2, 0)
        reg2 = json.loads(out2)["industries"][0]["maturity_and_region"]["region"]
        self.assertTrue(reg2["requested"])
        self.assertFalse(reg2["matched"])
        self.assertIn("us-east-1", reg2["suggested_regions"])

    def test_path_traversal_and_invalid_industry_ids_rejected(self) -> None:
        bad_ids = [
            "../manifest",
            "../../etc/passwd",
            "retail/cpg",
            "Retail_CPG",
            "retail-cpg",
            "retail_cpg.yaml",
            "",
        ]
        for bad in bad_ids:
            with self.subTest(bad_id=bad):
                with self.assertRaises(ral.RefArchLookupError) as ctx:
                    ral.run_cli(["--industry", bad, "--local-dir", str(self.fixture_dir)])
                self.assertEqual(ctx.exception.code, "invalid_industry_id")
                self.assertEqual(ctx.exception.exit_code, ral.EXIT_INVALID_ARG)

    def test_unknown_industry_returns_suggestions(self) -> None:
        with self.assertRaises(ral.RefArchLookupError) as ctx:
            ral.run_cli(["--industry", "retial_cpg", "--local-dir", str(self.fixture_dir)])
        err = ctx.exception
        self.assertEqual(err.code, "unknown_industry")
        self.assertEqual(err.exit_code, ral.EXIT_NOT_FOUND)
        payload = err.to_payload()
        self.assertFalse(payload["ok"])
        suggestion_ids = [s["id"] for s in payload["error"]["suggestions"]]
        self.assertIn("retail_cpg", suggestion_ids)

    def test_simulated_network_errors_return_structured_json(self) -> None:
        # Simulate Compliance Security Profile / DNS block via URLError
        with mock.patch.object(ral, "urlopen", side_effect=URLError("outbound blocked by CSP")):
            with self.assertRaises(ral.RefArchLookupError) as ctx:
                ral.run_cli(["--list", "--base-url", "https://example.invalid/app"])
        err = ctx.exception
        self.assertEqual(err.code, "network_error")
        self.assertEqual(err.exit_code, ral.EXIT_NETWORK_ERROR)
        payload = err.to_payload()
        self.assertIn("Compliance Security Profile", payload["error"]["hint"])

        # Simulate HTTP 403 Forbidden
        http_403 = HTTPError(
            url="https://example.invalid/app/architectures/manifest.json",
            code=403,
            msg="Forbidden",
            hdrs={},  # type: ignore[arg-type]
            fp=None,
        )
        with mock.patch.object(ral, "urlopen", side_effect=http_403):
            with self.assertRaises(ral.RefArchLookupError) as ctx2:
                ral.run_cli(["--list", "--base-url", "https://example.invalid/app"])
        self.assertEqual(ctx2.exception.code, "network_error")
        self.assertEqual(ctx2.exception.exit_code, ral.EXIT_NETWORK_ERROR)

    def test_defensive_alternate_resource_schemas(self) -> None:
        # First test dict-wrapped manifest {"industries": [...]}
        (self.fixture_dir / "architectures" / "manifest.json").write_text(
            json.dumps(
                {
                    "industries": [
                        {"id": "retail_cpg", "label": "Retail & CPG", "built": True},
                    ]
                }
            ),
            encoding="utf-8",
        )
        code_l, out_l = ral.run_cli(["--list", "--local-dir", str(self.fixture_dir)])
        self.assertEqual(code_l, 0)
        self.assertEqual(json.loads(out_l)["industries"][0]["id"], "retail_cpg")

        # Next test direct dict keyed by industry for manifest, reverse aliases,
        # dict connectors, dict accelerators, stage-bucketed stages, and feature-keyed regions.json
        (self.fixture_dir / "architectures" / "manifest.json").write_text(
            json.dumps({"retail_cpg": {"label": "Retail & CPG", "built": True}}),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "aliases.json").write_text(
            json.dumps({"shopper": "retail_cpg"}), encoding="utf-8"
        )
        (self.fixture_dir / "resources" / "connectors.json").write_text(
            json.dumps({"sap_erp": {"name": "SAP Lakeflow", "type": "ERP"}}),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "accelerators.json").write_text(
            json.dumps(
                {
                    "retail_cpg": [
                        {"name": "Store Promo Optimizer", "url": "https://example.org/promo"}
                    ]
                }
            ),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "stages.json").write_text(
            json.dumps({"GA": ["Unity Catalog"], "Beta": ["Metric Views"]}),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "regions.json").write_text(
            json.dumps(
                {
                    "Unity Catalog": {"aws": ["us-west-2"]},
                    "Metric Views": {"aws": {"us-west-2": "Public Preview"}},
                }
            ),
            encoding="utf-8",
        )

        code_s, out_s = ral.run_cli(
            ["--search", "shopper", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_s, 0)
        self.assertEqual(json.loads(out_s)["best_match"]["id"], "retail_cpg")

        code_i, out_i = ral.run_cli(
            [
                "--industry",
                "retail_cpg",
                "--cloud",
                "aws",
                "--region",
                "us-west-2",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code_i, 0)
        board = json.loads(out_i)["industries"][0]
        self.assertEqual(board["accelerators"][0]["name"], "Store Promo Optimizer")
        self.assertEqual(board["maturity_and_region"]["region"]["matched_region"], "us-west-2")
        self.assertEqual(
            board["maturity_and_region"]["region"]["preview_or_limited"]["Metric Views"],
            "Public Preview",
        )

    def test_current_reference_architecture_schemas(self) -> None:
        manifest = [
            {"id": "retail", "label": "Retail", "built": True},
            {"id": "transport_shipping", "label": "Transport & Logistics", "built": True},
        ]
        (self.fixture_dir / "architectures" / "manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        (self.fixture_dir / "architectures" / "retail.yaml").write_text(
            """\
name: Retail
description: Inventory, merchandising, and omnichannel retail planning.
sources:
  - name: Salesforce Commerce
    category: E-Commerce Platform
    connector: salesforce
    core: true
cloud_integrations:
  - name: Third Party
    tiles:
      - name: Weather & Local Events
        category: External Signals
        summary: Forecast signals for store-level demand models.
pipelines:
  - name: Technical
    tiles:
      - name: Data Engineers
        summary: Build governed inventory pipelines.
        uses:
          - [Lakeflow Connect, Managed ingestion]
          - [AI/BI, Governed inventory reporting]
consumers:
  - name: Applications
    tiles:
      - name: Demand Planning Hub
        category: Databricks Apps
agent_usecases:
  - name: Genie Agents
    tiles:
      - name: Inventory Agent
        summary: Answer inventory and stockout questions.
        questions:
          - Which stores will stock out next week?
  - name: Business Use Cases
    tiles:
      - name: Demand Forecasting
        problem: Store-level forecasts do not react to current inventory signals.
        components: [Model Serving, Unity Catalog]
medallion:
  Bronze: Raw commerce and inventory events.
  Silver: Conformed products and stores.
  Gold: Forecast and in-stock metrics.
""",
            encoding="utf-8",
        )
        (self.fixture_dir / "architectures" / "transport_shipping.yaml").write_text(
            "name: Transport & Logistics\ndescription: Fleet routing and port operations.\n",
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "aliases.json").write_text(
            json.dumps({"Demand Sensing": "Demand Forecasting"}), encoding="utf-8"
        )
        (self.fixture_dir / "resources" / "connectors.json").write_text(
            json.dumps(
                {
                    "salesforce": {
                        "n": "Salesforce",
                        "slug": "salesforce-concepts",
                        "reSrc": "salesforce(?!.*marketing)",
                        "reFlags": "i",
                    }
                }
            ),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "accelerators.json").write_text(
            json.dumps(
                {
                    "Demand Forecasting": {
                        "n": "Fine-Grained Demand Forecasting",
                        "u": "https://github.com/databricks-industry-solutions/fine-grained-demand-forecasting",
                        "note": "Forecast demand at SKU-store grain.",
                    }
                }
            ),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "stages.json").write_text(
            json.dumps(
                {
                    "generated": "2026-11-19",
                    "source": "https://docs.databricks.com/aws/en/release-notes/release-types",
                    "products": {
                        "Lakeflow Connect": {"aws": "GA", "azure": "GA", "gcp": "GA"},
                        "AI/BI": {"aws": "GA", "azure": "GA", "gcp": "GA"},
                        "Model Serving": {
                            "aws": "Public Preview",
                            "azure": "GA",
                            "gcp": "GA",
                        },
                    },
                }
            ),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "regions.json").write_text(
            json.dumps(
                {
                    "generated": "2026-11-19",
                    "clouds": {
                        "aws": {
                            "regions": [
                                {"code": "us-west-2", "loc": "US West (Oregon)"},
                                {"code": "us-east-1", "loc": "US East (N. Virginia)"},
                            ],
                            "features": {
                                "AI/BI": {"us-west-2": True, "us-east-1": True},
                                "Model Serving": {"us-west-2": False, "us-east-1": True},
                            },
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "links.json").write_text(
            json.dumps(
                {
                    "Lakeflow Connect": {"doc": "ingestion/lakeflow-connect/"},
                    "AI/BI": {"doc": "ai-bi/"},
                    "Model Serving": {"doc": "machine-learning/model-serving/"},
                }
            ),
            encoding="utf-8",
        )
        (self.fixture_dir / "resources" / "platform_docs.json").write_text(
            json.dumps(
                {
                    "apps": [
                        {
                            "n": "Databricks Apps",
                            "p": "dev-tools/databricks-apps/",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        search_code, search_out = ral.run_cli(
            ["--search", "demand sensing", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(search_code, 0)
        self.assertEqual(json.loads(search_out)["best_match"]["id"], "retail")

        workload_code, workload_out = ral.run_cli(
            ["--search", "inventory forecasting", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(workload_code, 0)
        self.assertEqual(json.loads(workload_out)["best_match"]["id"], "retail")

        code, out = ral.run_cli(
            [
                "--industry",
                "retail",
                "--cloud",
                "aws",
                "--region",
                "us-west-2",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code, 0)
        board = json.loads(out)["industries"][0]

        self.assertEqual(
            board["sources"]["matched_connectors"][0]["name"],
            "Salesforce",
        )
        self.assertEqual(
            [item["name"] for item in board["cloud_integrations"]["items"]],
            ["Weather & Local Events"],
        )
        self.assertIn("Lakeflow Connect", board["pipelines"][0]["components"])
        self.assertEqual(
            {usecase["name"] for usecase in board["agent_usecases"]},
            {"Inventory Agent", "Demand Forecasting"},
        )
        inventory_agent = next(
            usecase
            for usecase in board["agent_usecases"]
            if usecase["name"] == "Inventory Agent"
        )
        self.assertEqual(len(inventory_agent["sample_questions"]), 1)
        self.assertEqual(
            board["accelerators"][0]["name"],
            "Fine-Grained Demand Forecasting",
        )

        stages = board["maturity_and_region"]["stages"]
        self.assertEqual(
            stages["non_ga_flags"],
            [{"feature": "Model Serving", "stage": "Public Preview"}],
        )
        self.assertNotIn("2026-11-19", stages["stage_counts"])

        region = board["maturity_and_region"]["region"]
        self.assertTrue(region["matched"])
        self.assertEqual(region["matched_region"], "us-west-2")
        self.assertIn("Model Serving", region["unavailable_features"])

        docs = {doc["component"]: doc for doc in board["implementation_docs"]}
        self.assertEqual(
            docs["Lakeflow Connect"]["url"],
            "https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/",
        )
        self.assertEqual(
            docs["Databricks Apps"]["url"],
            "https://docs.databricks.com/aws/en/dev-tools/databricks-apps/",
        )

    def test_fallback_yaml_parser_when_pyyaml_absent(self) -> None:
        with mock.patch.object(ral, "yaml", None):
            code, out = ral.run_cli(
                ["--industry", "retail_cpg", "--local-dir", str(self.fixture_dir)]
            )
        self.assertEqual(code, 0)
        board = json.loads(out)["industries"][0]
        self.assertEqual(board["industry"]["name"], "Retail & CPG")
        self.assertEqual(board["sources"]["core_count"], 2)
        self.assertEqual(len(board["agent_usecases"][0]["sample_questions"]), 2)

    def test_subprocess_cli_clean_stdout_and_error_exit(self) -> None:
        ok_proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "--industry",
                "retail_cpg",
                "--cloud",
                "gcp",
                "--local-dir",
                str(self.fixture_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok_proc.returncode, 0, msg=ok_proc.stderr)
        self.assertEqual(ok_proc.stderr, "")
        parsed = json.loads(ok_proc.stdout)
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["cloud"], "gcp")

        err_proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "--industry",
                "../evil",
                "--local-dir",
                str(self.fixture_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(err_proc.returncode, 0)
        self.assertEqual(err_proc.stderr, "")
        err_parsed = json.loads(err_proc.stdout)
        self.assertFalse(err_parsed["ok"])
        self.assertEqual(err_parsed["error"]["code"], "invalid_industry_id")

    def test_implementation_docs_across_clouds_aws_azure_gcp(self) -> None:
        # AWS
        code_aws, out_aws = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "aws", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_aws, 0)
        aws_docs = json.loads(out_aws)["industries"][0]["implementation_docs"]
        self.assertTrue(aws_docs)
        for entry in aws_docs:
            self.assertEqual(set(entry.keys()), {"component", "url", "cloud", "source"})
            self.assertEqual(entry["cloud"], "aws")
            self.assertIn(entry["source"], ("links", "platform_docs"))
            self.assertIn("docs.databricks.com/aws/", entry["url"])
        aws_by_comp = {d["component"]: d for d in aws_docs}
        self.assertIn("Auto Loader", aws_by_comp)
        self.assertEqual(aws_by_comp["Auto Loader"]["source"], "links")
        self.assertEqual(
            aws_by_comp["Metric Views"]["url"],
            "https://docs.databricks.com/aws/en/metric-views/index.html",
        )
        self.assertEqual(
            aws_by_comp["AI/BI Dashboards"]["url"],
            "https://docs.databricks.com/aws/en/dashboards/index.html",
        )
        self.assertEqual(
            aws_by_comp["sap_erp"]["url"],
            "https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/sap.html",
        )
        self.assertIn("Mosaic AI Agent Framework", aws_by_comp)
        # Unity Catalog deduplicated in favor of links.json despite trailing-slash difference
        self.assertEqual(aws_by_comp["Unity Catalog"]["source"], "links")
        uc_entries = [d for d in aws_docs if "unity-catalog" in d["url"]]
        self.assertEqual(len(uc_entries), 1)
        # Lakeflow Connect comes from platform_docs.json
        self.assertEqual(aws_by_comp["Lakeflow Connect"]["source"], "platform_docs")
        # Third-party and unmatched components excluded
        self.assertNotIn("SAP S/4HANA", aws_by_comp)
        self.assertNotIn("Amazon S3", aws_by_comp)
        self.assertNotIn("Azure Event Hubs", aws_by_comp)
        self.assertNotIn("Vector Search", aws_by_comp)

        # Azure
        code_az, out_az = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "azure", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_az, 0)
        az_docs = json.loads(out_az)["industries"][0]["implementation_docs"]
        self.assertTrue(az_docs)
        for entry in az_docs:
            self.assertEqual(entry["cloud"], "azure")
            self.assertIn("learn.microsoft.com/en-us/azure/databricks/", entry["url"])
        az_by_comp = {d["component"]: d for d in az_docs}
        self.assertEqual(
            az_by_comp["Metric Views"]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/metric-views/",
        )
        self.assertEqual(
            az_by_comp["AI/BI Dashboards"]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/dashboards/",
        )
        self.assertEqual(
            az_by_comp["sap_erp"]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/ingestion/lakeflow-connect/sap",
        )
        # AWS-only plain URL excluded on Azure
        self.assertNotIn("Mosaic AI Agent Framework", az_by_comp)
        self.assertNotIn("Azure Event Hubs", az_by_comp)

        # GCP
        code_gcp, out_gcp = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "gcp", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_gcp, 0)
        gcp_docs = json.loads(out_gcp)["industries"][0]["implementation_docs"]
        self.assertTrue(gcp_docs)
        for entry in gcp_docs:
            self.assertEqual(entry["cloud"], "gcp")
            self.assertTrue(
                "docs.gcp.databricks.com/" in entry["url"]
                or "docs.databricks.com/gcp/" in entry["url"],
                msg=f"Unexpected GCP doc URL: {entry['url']}",
            )
        gcp_by_comp = {d["component"]: d for d in gcp_docs}
        self.assertEqual(
            gcp_by_comp["Metric Views"]["url"],
            "https://docs.databricks.com/gcp/en/metric-views/index.html",
        )
        self.assertEqual(
            gcp_by_comp["AI/BI Dashboards"]["url"],
            "https://docs.gcp.databricks.com/en/dashboards/index.html",
        )
        # AWS+Azure-only and AWS-only entries omitted on GCP
        self.assertNotIn("Databricks Workflows", gcp_by_comp)
        self.assertNotIn("Genie Spaces", gcp_by_comp)
        self.assertNotIn("Mosaic AI Agent Framework", gcp_by_comp)

    def test_implementation_docs_defensive_links_schemas(self) -> None:
        # 1. Top-level cloud-keyed map with shared common section
        (self.fixture_dir / "resources" / "links.json").write_text(
            json.dumps(
                {
                    "aws": {
                        "Auto Loader": "https://docs.databricks.com/aws/en/ingestion/auto-loader/",
                    },
                    "azure": {
                        "Auto Loader": "https://learn.microsoft.com/en-us/azure/databricks/ingestion/auto-loader/",
                    },
                    "gcp": {
                        "Auto Loader": "https://docs.gcp.databricks.com/en/ingestion/auto-loader/",
                    },
                    "common": {
                        "Metric Views": "https://docs.databricks.com/{cloud}/en/metric-views/",
                    },
                }
            ),
            encoding="utf-8",
        )
        code, out = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "gcp", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code, 0)
        by_comp = {
            d["component"]: d
            for d in json.loads(out)["industries"][0]["implementation_docs"]
        }
        self.assertEqual(
            by_comp["Auto Loader"]["url"],
            "https://docs.gcp.databricks.com/en/ingestion/auto-loader/",
        )
        self.assertEqual(
            by_comp["Metric Views"]["url"],
            "https://docs.databricks.com/gcp/en/metric-views/",
        )

        # 2. Top-level list of entry dicts + per-key list of multi-cloud URLs
        (self.fixture_dir / "resources" / "links.json").write_text(
            json.dumps(
                [
                    {
                        "component": "Auto Loader",
                        "urls": {
                            "aws": "https://docs.databricks.com/aws/en/ingestion/auto-loader/",
                            "azure": "https://learn.microsoft.com/en-us/azure/databricks/ingestion/auto-loader/",
                        },
                    },
                    {
                        "name": "Databricks Workflows",
                        "cloud": "azure",
                        "url": "https://learn.microsoft.com/en-us/azure/databricks/jobs/",
                    },
                    {
                        "name": "Databricks Workflows",
                        "cloud": "aws",
                        "url": "https://docs.databricks.com/aws/en/jobs/",
                    },
                    {
                        "component": "Genie Spaces",
                        "url": [
                            "https://docs.databricks.com/aws/en/genie/",
                            "https://learn.microsoft.com/en-us/azure/databricks/genie/",
                            "https://docs.gcp.databricks.com/en/genie/",
                        ],
                    },
                ]
            ),
            encoding="utf-8",
        )
        code2, out2 = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "azure", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code2, 0)
        docs2 = json.loads(out2)["industries"][0]["implementation_docs"]
        by_comp2 = {d["component"]: d for d in docs2}
        self.assertEqual(
            by_comp2["Databricks Workflows"]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/jobs/",
        )
        self.assertEqual(
            by_comp2["Genie Spaces"]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/genie/",
        )
        self.assertTrue(all(d["cloud"] == "azure" for d in docs2))

        # 3. Wrapped & nested category dict + {docs_host}/{docs_base} templates + api-docs + bad values
        (self.fixture_dir / "resources" / "links.json").write_text(
            json.dumps(
                {
                    "version": "2",
                    "links": {
                        "ingestion": {
                            "Auto Loader": "https://{docs_host}/en/ingestion/auto-loader/index.html",
                            "bad_null": None,
                            "bad_int": 123,
                        },
                        "analytics": {
                            "Metric Views": "{docs_base}/metric-views/",
                            "Genie Spaces": "https://api-docs.databricks.com/api/workspace/genie",
                        },
                    },
                }
            ),
            encoding="utf-8",
        )
        code3, out3 = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "azure", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code3, 0)
        docs3 = json.loads(out3)["industries"][0]["implementation_docs"]
        by_comp3: dict[str, list[dict[str, str]]] = {}
        for doc in docs3:
            by_comp3.setdefault(doc["component"], []).append(doc)
        self.assertEqual(
            by_comp3["Auto Loader"][0]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/ingestion/auto-loader/",
        )
        self.assertEqual(
            by_comp3["Metric Views"][0]["url"],
            "https://learn.microsoft.com/en-us/azure/databricks/metric-views/",
        )
        # links.json entry takes priority before platform_docs.json for Genie Spaces
        self.assertEqual(
            by_comp3["Genie Spaces"][0]["url"],
            "https://api-docs.databricks.com/api/workspace/genie",
        )
        self.assertEqual(by_comp3["Genie Spaces"][0]["source"], "links")

    def test_implementation_docs_graceful_when_links_absent_and_http_404(self) -> None:
        # Local fixture without resources/links.json still works via platform_docs.json
        (self.fixture_dir / "resources" / "links.json").unlink()
        code, out = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "aws", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code, 0)
        impl_docs = json.loads(out)["industries"][0]["implementation_docs"]
        self.assertTrue(impl_docs)
        self.assertTrue(all(d["source"] == "platform_docs" for d in impl_docs))
        self.assertIn("Unity Catalog", {d["component"] for d in impl_docs})

        # Without both links.json and platform_docs.json, returns empty list cleanly
        (self.fixture_dir / "resources" / "platform_docs.json").unlink()
        code_empty, out_empty = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "aws", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_empty, 0)
        self.assertEqual(json.loads(out_empty)["industries"][0]["implementation_docs"], [])

        # Remote HTTP 404 on resources/links.json is handled gracefully
        class _FakeResp:
            def __init__(self, body: bytes) -> None:
                self._body = body
                self.headers = mock.Mock()
                self.headers.get_content_charset.return_value = "utf-8"

            def read(self) -> bytes:
                return self._body

            def __enter__(self) -> "_FakeResp":
                return self

            def __exit__(self, *args: object) -> None:
                return None

        def fake_urlopen(req: object, timeout: float = 15.0) -> _FakeResp:
            url = getattr(req, "full_url", str(req))
            if url.endswith("architectures/retail_cpg.yaml"):
                return _FakeResp(RETAIL_YAML.encode("utf-8"))
            raise HTTPError(url=url, code=404, msg="Not Found", hdrs={}, fp=None)  # type: ignore[arg-type]

        with mock.patch.object(ral, "urlopen", side_effect=fake_urlopen):
            code_http, out_http = ral.run_cli(
                ["--industry", "retail_cpg", "--cloud", "aws", "--base-url", "https://example.invalid/app"]
            )
        self.assertEqual(code_http, 0)
        self.assertEqual(json.loads(out_http)["industries"][0]["implementation_docs"], [])

    def test_implementation_docs_dedup_capping_and_markdown_rendering(self) -> None:
        # Build 35 unique matched links + duplicates targeting components present in retail_cpg
        many_links: dict[str, object] = {}
        for idx in range(35):
            many_links[f"Auto Loader Topic {idx:02d}"] = {
                "aliases": ["Auto Loader"],
                "aws": f"https://docs.databricks.com/aws/en/ingestion/auto-loader/topic-{idx:02d}/",
                "azure": f"https://learn.microsoft.com/en-us/azure/databricks/ingestion/auto-loader/topic-{idx:02d}/",
            }
        # Duplicate URL without trailing slash
        many_links["Auto Loader Duplicate"] = {
            "aliases": ["Auto Loader"],
            "aws": "https://docs.databricks.com/aws/en/ingestion/auto-loader/topic-00",
        }
        (self.fixture_dir / "resources" / "links.json").write_text(
            json.dumps(many_links), encoding="utf-8"
        )

        code_json, out_json = ral.run_cli(
            ["--industry", "retail_cpg", "--cloud", "aws", "--local-dir", str(self.fixture_dir)]
        )
        self.assertEqual(code_json, 0)
        docs = json.loads(out_json)["industries"][0]["implementation_docs"]
        self.assertEqual(len(docs), ral.MAX_IMPLEMENTATION_DOCS)
        canonical_urls = [ral._canonical_url_key(d["url"]) for d in docs]
        self.assertEqual(len(canonical_urls), len(set(canonical_urls)))

        # Markdown rendering includes Implementation docs subsection
        code_md, out_md = ral.run_cli(
            [
                "--industry",
                "retail_cpg",
                "--cloud",
                "azure",
                "--format",
                "markdown",
                "--local-dir",
                str(self.fixture_dir),
            ]
        )
        self.assertEqual(code_md, 0)
        self.assertIn("### Implementation docs (`azure`)", out_md)
        self.assertIn("learn.microsoft.com/en-us/azure/databricks/", out_md)
        self.assertIn("(`links`)", out_md)


if __name__ == "__main__":
    unittest.main()
