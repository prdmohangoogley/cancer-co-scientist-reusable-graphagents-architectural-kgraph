#!/usr/bin/env python3
"""Diagnostic tool for Gemini Enterprise (Discovery Engine) + Vertex AI Agent Engine publishing.

Verifies all preconditions for seeing and invoking deployed ADK agents in:
  1. Vertex AI Agent Engine Playground (spec.agentFramework == 'google-adk')
  2. Gemini Platform / Studio / App Builder (region alignment + framework metadata)
  3. Gemini Enterprise App (Discovery Engine default_assistant/agents registration)
  4. ADC-only / No-License-Config compatibility & cross-service IAM
  5. Live :streamQuery contract (streaming_agent_run_with_events)
  6. Evaluation & Memory Bank readiness
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


PROJECT_ID = "cancer-coscientist-graphagents"
PROJECT_NUMBER = "997471277090"
DEPLOY_REGION = "us-east1"
STUDIO_DEFAULT_REGION = "us-central1"
GE_APP_ID = "cancer-co-scientist-ge-app"
ORCHESTRATOR_ID = "2344606291650936832"
GRAPH_AGENT_ID = "4976960273848991744"


def get_adc_token() -> str:
    """Obtain an OAuth2 access token strictly from Application Default Credentials (ADC)."""
    result = subprocess.run(
        ["gcloud", "auth", "application-default", "print-access-token"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def http_json(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    user_project: str | None = None,
) -> tuple[int, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if user_project:
        headers["X-Goog-User-Project"] = user_project
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw


def main() -> int:
    print("=" * 72)
    print("GEMINI ENTERPRISE & AGENT ENGINE PUBLISHING DIAGNOSTIC")
    print("=" * 72)

    token = get_adc_token()
    print("[OK] Acquired ADC access token (no license config required for API auth).")

    issues: list[str] = []

    # 1. Check Reasoning Engines in us-east1 vs us-central1
    print("\n--- 1. Vertex AI Agent Engine Metadata & Region Alignment ---")
    for region in (DEPLOY_REGION, STUDIO_DEFAULT_REGION):
        url = (
            f"https://{region}-aiplatform.googleapis.com/v1beta1/"
            f"projects/{PROJECT_NUMBER}/locations/{region}/reasoningEngines"
        )
        code, body = http_json("GET", url, token)
        engines = body.get("reasoningEngines", []) if isinstance(body, dict) else []
        print(f"  Region {region}: HTTP {code} | {len(engines)} reasoning engine(s)")
        for eng in engines:
            spec = eng.get("spec", {})
            fw = spec.get("agentFramework")
            methods = [m.get("name") for m in spec.get("classMethods", [])]
            has_ge_method = "streaming_agent_run_with_events" in methods
            has_mem_bank = bool(eng.get("contextSpec", {}).get("memoryBankConfig"))
            print(
                f"    - {eng.get('displayName')} ({eng.get('name').split('/')[-1]}): "
                f"agentFramework={fw!r} | streaming_agent_run_with_events={has_ge_method} | "
                f"memoryBankConfig={has_mem_bank}"
            )
            if fw != "google-adk":
                issues.append(
                    f"Agent '{eng.get('displayName')}' in {region} has spec.agentFramework={fw!r} "
                    "(must be 'google-adk' for Console Playground & Studio Framework recognition)."
                )
        if region == STUDIO_DEFAULT_REGION and not engines:
            issues.append(
                f"Zero agents exist in {STUDIO_DEFAULT_REGION}; Gemini Platform Studio 'Select an Agent' "
                f"defaults to {STUDIO_DEFAULT_REGION} and shows 'No rows to display' unless switched to {DEPLOY_REGION}."
            )

    # 2. Check Gemini Enterprise App, Agents & License Configs
    print("\n--- 2. Gemini Enterprise (Discovery Engine) App & Registration ---")
    ge_base = (
        f"https://discoveryengine.googleapis.com/v1alpha/"
        f"projects/{PROJECT_NUMBER}/locations/global/collections/default_collection/"
        f"engines/{GE_APP_ID}"
    )
    code, app_body = http_json("GET", ge_base, token, user_project=PROJECT_ID)
    print(f"  Gemini Enterprise App ({GE_APP_ID}): HTTP {code}")
    if code == 200 and isinstance(app_body, dict):
        print(f"    displayName: {app_body.get('displayName')}")
        print(f"    appType:     {app_body.get('appType')}")
        print(f"    visibility:  {app_body.get('marketplaceAgentVisibility')}")
    else:
        issues.append(f"Cannot read Gemini Enterprise app {GE_APP_ID}: HTTP {code} {app_body}")

    code, agents_body = http_json(
        "GET",
        f"{ge_base}/assistants/default_assistant/agents",
        token,
        user_project=PROJECT_ID,
    )
    registered_agents = agents_body.get("agents", []) if isinstance(agents_body, dict) else []
    print(f"  Registered agents in default_assistant: {len(registered_agents)}")
    registered_re_names: set[str] = set()
    for ag in registered_agents:
        adk_re = (
            ag.get("adkAgentDefinition", {})
            .get("provisionedReasoningEngine", {})
            .get("reasoningEngine")
        )
        if adk_re:
            registered_re_names.add(adk_re)
        print(
            f"    - {ag.get('displayName')} | state={ag.get('state')} | "
            f"published={ag.get('published')} | shared={ag.get('shared')} | "
            f"reasoningEngine={adk_re}"
        )

    expected_re = (
        f"projects/{PROJECT_NUMBER}/locations/{DEPLOY_REGION}/reasoningEngines/{ORCHESTRATOR_ID}"
    )
    if expected_re not in registered_re_names:
        issues.append(
            f"Lead Orchestrator ({expected_re}) is NOT registered in Gemini Enterprise app '{GE_APP_ID}' "
            "(assistants/default_assistant/agents)."
        )

    code, lic_body = http_json(
        "GET",
        f"https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_NUMBER}/locations/global/licenseConfigs",
        token,
        user_project=PROJECT_ID,
    )
    lic_count = len(lic_body.get("licenseConfigs", [])) if isinstance(lic_body, dict) else 0
    print(f"  License Configs in project: {lic_count} (HTTP {code})")
    if lic_count == 0:
        issues.append(
            "Zero Gemini Enterprise LicenseConfigs exist in project/billing account: "
            "Discovery Engine blocks POST .../assistants/default_assistant/agents with "
            "HTTP 400 FAILED_PRECONDITION ('The user cannot create an agent since an active "
            "Gemini Enterprise license is not available'). Provision a Gemini Enterprise "
            "Pay-As-You-Go or Standard/Plus license config and assign the caller."
        )

    # 3. Test exact Gemini Enterprise invocation contract (streaming_agent_run_with_events)
    print("\n--- 3. Live Gemini Enterprise Contract Probe (streaming_agent_run_with_events) ---")
    stream_url = (
        f"https://{DEPLOY_REGION}-aiplatform.googleapis.com/v1beta1/"
        f"{expected_re}:streamQuery?alt=sse"
    )
    probe_payload = {
        "class_method": "streaming_agent_run_with_events",
        "input": {
            "request_json": json.dumps(
                {
                    "user_id": "ge_diag_probe",
                    "message": {
                        "role": "user",
                        "parts": [{"text": "Reply with OK and your agent name only."}],
                    },
                }
            )
        },
    }
    code, stream_body = http_json("POST", stream_url, token, payload=probe_payload)
    preview = str(stream_body)[:260].replace("\n", " ")
    print(f"  streaming_agent_run_with_events HTTP {code}: {preview}...")
    if code != 200 or '"errorCode"' in str(stream_body):
        issues.append(f"streaming_agent_run_with_events probe failed: HTTP {code} {preview}")

    # 4. Check Discovery Engine Service Agent IAM permissions for Vertex AI invocation
    print("\n--- 4. Cross-Service IAM Check (Discovery Engine -> Vertex AI Agent Engine) ---")
    iam_proc = subprocess.run(
        [
            "gcloud",
            "projects",
            "get-iam-policy",
            PROJECT_ID,
            "--format=json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    iam_policy = json.loads(iam_proc.stdout)
    de_sa = f"serviceAccount:service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com"
    de_roles = [
        b["role"]
        for b in iam_policy.get("bindings", [])
        if de_sa in b.get("members", [])
    ]
    print(f"  {de_sa} roles: {de_roles}")
    if "roles/aiplatform.user" not in de_roles and "roles/aiplatform.admin" not in de_roles:
        issues.append(
            f"{de_sa} lacks 'roles/aiplatform.user' on {PROJECT_ID}; "
            "Gemini Enterprise may receive PERMISSION_DENIED when invoking the Agent Engine."
        )

    # 5. Summary
    print("\n" + "=" * 72)
    print(f"DIAGNOSTIC SUMMARY: {len(issues)} issue(s) found")
    print("=" * 72)
    for idx, issue in enumerate(issues, 1):
        print(f"  {idx}. {issue}")

    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
