"""#628: `deploy/beta-instance/template.yaml` gives the box no more than it needs.

Run: uv run --no-project --with pytest pytest tests/install

The job that runs these tests has no YAML parser (only pytest), and CloudFormation's short
tags (`!Ref`, `!Sub`) would need one of their own, so this reads the template as text: the
egress rules of the security group, the actions of the role's one policy, and a reason for
every finding that is suppressed. cfn-nag, checkov and cfn-guard themselves run by hand
(docs/beta-instance.md); a deploy proves the policy is enough.
"""

from __future__ import annotations

import re
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "deploy" / "beta-instance" / "template.yaml"

AGENT_ACTIONS = {
    "ssm:UpdateInstanceInformation",
    "ec2messages:AcknowledgeMessage", "ec2messages:DeleteMessage", "ec2messages:FailMessage",
    "ec2messages:GetEndpoint", "ec2messages:GetMessages", "ec2messages:SendReply",
    "ssmmessages:CreateControlChannel", "ssmmessages:CreateDataChannel",
    "ssmmessages:OpenControlChannel", "ssmmessages:OpenDataChannel",
}


def _text() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def _resource(name: str) -> str:
    """The lines of one resource: from `  <name>:` to the next resource or section."""
    m = re.search(rf"(?ms)^  {name}:\n(.*?)(?=^  \S|^\S)", _text())
    assert m, f"no resource {name} in {TEMPLATE.name}"
    return m.group(1)


def _code(block: str) -> str:
    return "\n".join(line for line in block.splitlines() if not line.lstrip().startswith("#"))


def test_the_security_group_lets_out_only_tcp_443_and_22() -> None:
    sg = _code(_resource("SecurityGroup"))
    assert "SecurityGroupIngress" not in sg
    egress = sg.split("SecurityGroupEgress:", 1)[1].split("Tags:", 1)[0]
    rules = re.split(r"\n\s*- ", egress)[1:]
    assert [re.search(r"FromPort: (\d+)", r).group(1) for r in rules] == ["443", "22"]
    for rule in rules:
        port = re.search(r"FromPort: (\d+)", rule).group(1)
        assert "IpProtocol: tcp" in rule and f"ToPort: {port}" in rule
        assert re.search(r"Description: \S", rule), rule


def test_the_role_has_one_policy_with_only_what_the_ssm_agent_needs() -> None:
    text = _code(_text())
    assert "AmazonSSMManagedInstanceCore" not in text
    role = _code(_resource("InstanceRole"))
    assert "Policies:" not in role  # no inline policy
    assert re.findall(r"ManagedPolicyArns:\n\s+- (.+)", role) == ["!Ref SsmAgentPolicy"]
    policy = _code(_resource("SsmAgentPolicy"))
    assert "Effect: Deny" not in policy and "ssm:GetParameter" not in policy
    actions = set(re.findall(r"(?m)^\s+(?:- |Action: )([a-z0-9]+:[A-Za-z*]+)\s*$", policy))
    assert actions == AGENT_ACTIONS
    # Registration on both resource types the action has, in this account and region only (review of !654).
    register = policy.split("Sid: RegisterInstance", 1)[1].split("- Sid:", 1)[0]
    assert re.findall(r"- !Sub (arn:\S+)", register) == [
        "arn:${AWS::Partition}:ec2:${AWS::Region}:${AWS::AccountId}:instance/*",
        "arn:${AWS::Partition}:ssm:${AWS::Region}:${AWS::AccountId}:managed-instance/*"]


def test_every_suppressed_finding_carries_its_reason() -> None:
    text = _text()
    skips = re.findall(r"- id: (CKV_AWS_\d+)\n\s+comment: (.+)", text)
    nags = re.findall(r"- id: ([WF]\d+)\n\s+reason: (.+)", text)
    cdk = re.findall(r"- id: (AwsSolutions-[A-Z]+\d+)\n\s+reason: (.+)", text)
    assert {i for i, _ in skips} == {"CKV_AWS_18", "CKV_AWS_21", "CKV_AWS_88"}
    # #630: what ASH's container scan (cdk-nag) and cfn-nag's warnings still reported after #628.
    assert sorted(i for i, _ in nags) == ["W13", "W35", "W5"]
    assert sorted(i for i, _ in cdk) == ["AwsSolutions-EC28", "AwsSolutions-EC29", "AwsSolutions-IAM5", "AwsSolutions-S1"]
    assert all(len(why.strip()) > 20 for _, why in skips + nags + cdk)
    assert len(re.findall(r"- id: ", text)) == len(skips) + len(nags) + len(cdk)  # no id without its reason
    # cfn-guard takes no reason: each suppressed rule is named, with its reason, in a comment.
    guard = re.findall(r"(?m)^\s+- ([A-Z0-9_]{8,})\s*$", text)
    assert guard and len(guard) == len(set(guard))
    for rule in guard:
        assert re.search(rf"(?m)^\s+#\s+(?:\S+, )?{rule}\b.*\S", text), f"{rule} has no reason in a comment"
