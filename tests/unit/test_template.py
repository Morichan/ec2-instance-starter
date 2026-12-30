from pathlib import Path

import boto3
import pytest
from samtranslator.parser.parser import Parser
from samtranslator.translator.translator import Translator
from samtranslator.yaml_helper import yaml_parse


TEMPLATE = Path(__file__).resolve().parents[2] / "template.yaml"


@pytest.mark.parametrize("use_authorizer_role", [False, True])
@pytest.mark.parametrize("use_starter_role", [False, True])
def test_optional_execution_roles(use_authorizer_role, use_starter_role):
    """既存ロールを指定した関数では、SAM生成ロールを作成しない"""
    template = yaml_parse(TEMPLATE.read_text())
    parameters = {}
    for function, use_existing in (
        ("Authorizer", use_authorizer_role),
        ("EC2InstanceStarter", use_starter_role),
    ):
        if use_existing:
            parameters[function + "RoleArn"] = f"arn:aws:iam::123456789012:role/team/{function}"
        # SAM uploads local sources before translating the template.
        template["Resources"][function]["Properties"]["CodeUri"] = "s3://test-bucket/package.zip"

    session = boto3.Session(region_name="ap-northeast-1")
    translated = Translator({}, Parser(), boto_session=session).translate(
        template, parameter_values=parameters
    )
    resources = translated["Resources"]
    for function in ("Authorizer", "EC2InstanceStarter"):
        role = function + "Role"
        parameter = role + "Arn"
        condition = "Create" + role
        assert template["Parameters"][parameter]["Default"] == ""
        assert translated["Conditions"][condition] == {
            "Fn::Equals": [{"Ref": parameter}, ""]
        }
        assert resources[role]["Condition"] == condition
        assert resources[function]["Properties"]["Role"] == {
            "Fn::If": [condition, {"Fn::GetAtt": [role, "Arn"]}, parameters.get(parameter, "")]
        }

    output = translated["Outputs"]["EC2InstanceStarterIamRoleArn"]
    assert output["Value"] == {
        "Fn::If": [
            "CreateEC2InstanceStarterRole",
            {"Fn::GetAtt": ["EC2InstanceStarterRole", "Arn"]},
            {"Ref": "EC2InstanceStarterRoleArn"},
        ]
    }
