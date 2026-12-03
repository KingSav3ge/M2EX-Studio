"""Regression: the Codex launcher must retain Stage 22's campaign operations."""
import test_mcp as native


def test_campaign_tools_survive_codex_setup_over_real_stdio():
    # Reuse the native protocol harness without collecting or rerunning its tests.
    client = native.Protocol(methodName="test_a_whole_session")
    client.setUp()
    try:
        before = {p.relative_to(client.root): p.read_bytes()
                  for p in client.root.rglob("*") if p.is_file()}
        init = client.rpc("initialize", {"protocolVersion": "2025-06-18"})["result"]
        assert init["serverInfo"]["version"] == "2.0.0-stage22"
        client.rpc("notifications/initialized", notify=True)
        names = {t["name"] for t in client.rpc("tools/list")["result"]["tools"]}
        assert len(names) == 35
        assert {"studio_campaign", "studio_edit_campaign", "studio_faction", "studio_edit_faction",
                "studio_character", "studio_edit_character", "studio_objects", "studio_move_object"} <= names

        def tool(tool_name, **args):
            reply = client.tool(tool_name, **args)
            assert not reply.get("isError"), reply
            return reply["structuredContent"]

        tool("studio_open", mod=str(client.root))
        assert tool("studio_campaign")["settings"]["start_date"] == "1180 summer"
        tool("studio_edit_campaign", settings={"timescale": "0.50"})
        assert tool("studio_edit_faction", name="slave", fields={"denari": 123})["fields"]["denari"] == "123"
        assert tool("studio_edit_character", name="Bob", fields={"age": 40})["age"] == 40
        resource = tool("studio_objects")["objects"][0]
        tool("studio_move_object", kind="resource", tile=resource["tile"], to=[6, 5])
        assert "strat.object_position" not in {f["rule"] for f in tool("studio_check", only=["strat"])["findings"]}
        plan = tool("studio_plan_save")
        assert [c["file"] for c in plan["changes"]] == ["data/world/maps/campaign/imperial_campaign/descr_strat.txt"]
        assert all((client.root / rel).read_bytes() == body for rel, body in before.items())
        saved = tool("studio_save", label="Codex Stage 22 campaign regression")
        assert saved["saved"]
        assert tool("studio_undo_save", entry=saved["entry"])["undone"]
        assert all((client.root / rel).read_bytes() == body for rel, body in before.items())
        assert tool("studio_campaign")["settings"]["timescale"] == "2.00"
        assert tool("studio_character", name="Bob")["age"] == 30
    finally:
        client.tearDown()
