"""Render the README diagrams. Needs Graphviz and `pip install diagrams`.

Run from the repository root: python docs/render_diagrams.py
"""

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.compute import ECR, Lambda
from diagrams.aws.management import Cloudwatch
from diagrams.aws.security import IAMRole
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import User
from diagrams.onprem.container import Docker
from diagrams.onprem.iac import Terraform
from diagrams.onprem.vcs import Github
from diagrams.programming.framework import Fastapi
from diagrams.programming.language import Python
from diagrams.saas.cdn import Cloudflare

GRAPH = {"bgcolor": "white", "pad": "0.4", "nodesep": "0.7", "ranksep": "1.1", "fontsize": "18"}


def diagram(title: str, name: str) -> Diagram:
    return Diagram(title, filename=f"docs/{name}", show=False, direction="LR", graph_attr=GRAPH)


with diagram("From data to deployed model", "pipeline"):
    dev = User("developer")
    repo = Github("main branch\n+ data manifest")
    datasets = Cloudflare("R2 datasets")
    training = GithubActions("Train workflow")
    models = Cloudflare("R2 models")
    deploy = GithubActions("Deploy workflow")
    function = Lambda("serving API\nmodel embedded")
    client = User("API client")

    dev >> Edge(label="git push") >> repo >> Edge(label="triggers") >> training
    dev >> Edge(label="data push") >> datasets >> training
    training >> Edge(label="model +\nmanifests") >> models
    models >> Edge(label="newest\ncompatible") >> deploy
    training >> Edge(label="on success", style="dashed") >> deploy
    deploy >> function
    client >> Edge(label="/predict") >> function

with diagram("CI", "ci"):
    change = Github("pull request or\npush to main")

    with Cluster("terraform job"):
        validate = Terraform("fmt + validate")

    with Cluster("lint-test job"):
        lint = Python("ruff\nlint + format")
        test = Python("pytest")

    with Cluster("docker job"):
        build = Docker("build image")
        model = Python("train\nthrowaway model")
        smoke = Fastapi("smoke test\n/health, /predict")
        embedded = Docker("build\nLambda image")

    change >> validate
    change >> lint >> test
    change >> build >> model >> smoke >> embedded

with diagram("CD", "cd"):
    trigger = GithubActions("Train succeeded or\nserving code changed")

    with Cluster("Deploy workflow (GitHub runner)"):
        pull = Cloudflare("pull newest\ncompatible model")
        image = Docker("build image\nwith model inside")
        check = Fastapi("smoke test")

    with Cluster("AWS"):
        registry = ECR("push image")
        release = Terraform("terraform apply\ninfra/app")
        live = Lambda("live function")

    trigger >> pull >> image >> check >> registry >> release >> live

with diagram("AWS setup (once)", "bootstrap"):
    admin = User("you")
    apply = Terraform("terraform apply\ninfra/bootstrap")

    with Cluster("AWS"):
        images = ECR("image repository")
        deploy_role = IAMRole("deploy role\nmain branch only")
        function_role = IAMRole("function role\nlogs only")
        logs = Cloudwatch("log group")

    github = GithubActions("Deploy workflow")

    admin >> apply >> [images, deploy_role, function_role, logs]
    deploy_role << Edge(label="OIDC, no stored keys") << github
