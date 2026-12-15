"""The reader of a route comment (#344, workflow-routes build step 1): what it accepts,
what it refuses with the line and the reason, and that its work stays bounded."""

import time

import pytest

from kirocrew_ee.issue_radar.backend.route_reader import read_route


def route(*body, before="", after=""):
    """A route comment: the marker line, optional prose, one mermaid block."""
    return "\n".join(["<!-- factory-route -->", before, "```mermaid", *body, "```", after])


def pairs(*body):
    answer = read_route(route("flowchart LR", *body))
    assert "reason" not in answer, answer
    return answer["edges"]


#: The first diagram of the design's story (section "Story").
STORY = route(
    "flowchart LR",
    '  f["#301 export format"] --> ok["#302 Masha reads the format"]:::human',
    '  ok --> w["#303 writer"] & b["#304 download button"]',
    '  cr["#305 Masha: bucket and credentials"]:::human',
    '  w & b & cr --> t["#306 end-to-end test"]',
    "  classDef human fill:#ffe9a8,stroke:#b58900",
    before="The order of the CSV export.",
    after="Ask in the chat to change it.",
)


def test_the_design_example():
    assert read_route(STORY) == {
        "steps": [301, 302, 303, 304, 305, 306],
        "edges": [[301, 302], [302, 303], [302, 304], [303, 306], [304, 306], [305, 306]],
        "settings": {},
        "labels": {
            301: "#301 export format",
            302: "#302 Masha reads the format",
            303: "#303 writer",
            304: "#304 download button",
            305: "#305 Masha: bucket and credentials",
            306: "#306 end-to-end test",
        },
    }


@pytest.mark.parametrize("direction", ["TB", "TD", "BT", "RL", "LR"])
def test_every_direction(direction):
    assert read_route(route(f"flowchart {direction}", 'a["#1"]'))["steps"] == [1]


@pytest.mark.parametrize("node, label", [
    ('a["#1 square"]', "#1 square"), ('a("#1 round")', "#1 round"), ('a{{"#1 hexagon"}}', "#1 hexagon")])
def test_every_node_shape(node, label):
    assert read_route(route("flowchart LR", node))["labels"] == {1: label}


def test_arrows_with_and_without_text_and_without_spaces():
    assert pairs('a["#1"] --> b["#2"]', 'b -->|then| c["#3"]', 'c-->d["#4"]', "d --> |last| e[\"#5\"]") == [
        [1, 2], [2, 3], [3, 4], [4, 5]]


def test_ampersand_on_each_side_reads_all_pairs():
    assert pairs('a["#1"] & b["#2"] --> c["#3"]') == [[1, 3], [2, 3]]
    assert pairs('a["#1"] --> b["#2"] & c["#3"]') == [[1, 2], [1, 3]]
    assert pairs('a["#1"] & b["#2"] --> c["#3"] & d["#4"]') == [[1, 3], [1, 4], [2, 3], [2, 4]]


def test_a_repeated_pair_counts_once():
    assert pairs('a["#1"] --> b["#2"]', "a --> b", "a & a --> b") == [[1, 2]]
    many = [f'n{i}["#{i}"]' for i in range(1, 101)]
    full = " & ".join(f"n{i}" for i in range(1, 51)) + " --> " + " & ".join(f"n{i}" for i in range(51, 71))
    assert len(read_route(route("flowchart LR", *many, full, full))["edges"]) == 1000


def test_a_chain_reads_each_link():
    assert pairs('a["#1"] --> b["#2"] --> c["#3"]') == [[1, 2], [2, 3]]


def test_subgraph_classes_and_comments_are_grouping_only():
    answer = read_route(route(
        "flowchart TB",
        "%% a plain comment",
        "subgraph first",
        '  a["#1"]:::done --> b["#2"]',
        "end",
        'subgraph second["Masha"]',
        '  c("#3")',
        "end",
        "b --> c",
        "classDef done fill:#eee",
        "class a,b done",
    ))
    assert answer["edges"] == [[1, 2], [2, 3]]


def test_settings_are_kept_per_step():
    answer = read_route(route(
        "flowchart LR", 'a["#7 x"] --> b["#8 y"]', "%% a: kind=doc, crew=fireworks", "%% b:wait=2h",
        "%% note: this is prose, not a setting"))
    assert answer["settings"] == {7: {"kind": "doc", "crew": "fireworks"}, 8: {"wait": "2h"}}


@pytest.mark.parametrize("body, line, reason", [
    (['a["#1"] --- b["#2"]'], 5, "outside the accepted syntax"),
    (['a["#1"] -.-> b["#2"]'], 5, "outside the accepted syntax"),
    (['a@{ shape: rect, label: "#1" }'], 5, "outside the accepted syntax"),
    (['a[#1 unquoted]'], 5, "outside the accepted syntax"),
    (["style a fill:#f00"], 5, "outside the accepted syntax"),
    (["flowchart LR"], 5, "outside the accepted syntax"),
    (['a["#one"]'], 5, "node a has no #<number> at the start of its label"),
    (['a["step #1"]'], 5, "node a has no #<number> at the start of its label"),
    (['a["#1"] --> b'], 5, "node b has no #<number> at the start of its label"),
    (['a["#1"]', 'b["#1 again"]'], 6, "two nodes for #1"),
    (['a["#1"]', 'a["#2"]'], 6, "node a has two labels"),
    (["subgraph g", 'a["#1"]', "end", "a --> g"], 8, "an arrow ends on subgraph g"),
    (["subgraph g", 'a["#1"]', "end", "g --> a"], 8, "an arrow starts on subgraph g"),
    (['a["#1"] --> a'], 5, "an arrow from a to itself"),
    (['a["#1"] --> b["#2"]', 'b --> c["#3"]', "c --> a"], 7, "a cycle: the arrows come back to an earlier step"),
    (["subgraph g", 'a["#1"]'], 5, "a subgraph without end"),
    (["end"], 5, "end without a subgraph"),
    (["x" * 501], 5, "the line is longer than 500 characters"),
])
def test_every_refusal_has_its_line_and_reason(body, line, reason):
    assert read_route(route("flowchart LR", *body)) == {"line": line, "reason": reason}


def test_refusals_of_the_comment_itself():
    assert read_route("<!-- factory-route -->\nno diagram here") == {
        "line": 1, "reason": "no diagram: the comment holds no ```mermaid block"}
    two = route("flowchart LR", 'a["#1"]') + "\n```mermaid\nflowchart LR\n```"
    assert read_route(two) == {"line": 8, "reason": "more than one diagram"}
    assert read_route("hello\n```mermaid\nflowchart LR\n```")["line"] == 1
    assert read_route("<!-- factory-route -->\n```mermaid\nflowchart LR") == {
        "line": 2, "reason": "the diagram is not closed with ```"}
    assert read_route(route('a["#1"]')) == {
        "line": 4, "reason": "the diagram does not start with flowchart and a direction"}
    assert read_route(route()) == {
        "line": 3, "reason": "the diagram does not start with flowchart and a direction"}


def test_a_setting_for_a_missing_node_is_refused():
    assert read_route(route("flowchart LR", 'a["#1"]', "%% z: kind=doc")) == {
        "line": 6, "reason": "a setting for z, which is not a node of the diagram"}


def test_other_code_blocks_are_prose():
    text = route("flowchart LR", 'a["#1"]', before="```text\n```mermaid\n```")
    assert read_route(text)["steps"] == [1]


def test_the_size_limits():
    nodes = [f'n{i}["#{i}"]' for i in range(1, 202)]
    assert read_route(route("flowchart LR", *nodes)) == {"line": 205, "reason": "more than 200 nodes"}
    many = [f'n{i}["#{i}"]' for i in range(1, 101)]
    arrows = [" & ".join(f"n{i}" for i in range(1, 51)) + " --> " + " & ".join(f"n{i}" for i in range(51, 72))]
    assert read_route(route("flowchart LR", *many, *arrows)) == {"line": 105, "reason": "more than 1000 arrows"}


def test_blank_lines_return_fast():
    for text in ("<!-- factory-route -->" + "\n" * 65536,
                 route("flowchart LR", *([""] * 65536), 'a["#1"]')):
        started = time.monotonic()
        read_route(text)
        assert time.monotonic() - started < 0.5
