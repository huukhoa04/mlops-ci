"""Render the README diagrams. Needs Graphviz and `pip install diagrams`.

Run from the repository root: python docs/render_diagrams.py
"""

from diagrams import Cluster, Diagram, Edge
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import User
from diagrams.onprem.container import Docker
from diagrams.onprem.vcs import Github
from diagrams.programming.framework import Fastapi
from diagrams.programming.language import Python
from diagrams.saas.cdn import Cloudflare

GRAPH = {"bgcolor": "white", "pad": "0.4", "nodesep": "0.7", "ranksep": "1.1", "fontsize": "18"}


def diagram(title: str, name: str) -> Diagram:
    return Diagram(title, filename=f"docs/{name}", show=False, direction="LR", graph_attr=GRAPH)


with diagram("Training and serving", "pipeline"):
    dev = User("developer")
    repo = Github("main branch\n+ data manifest")

    with Cluster("Cloudflare R2"):
        datasets = Cloudflare("datasets/wine/\n<sha256>.csv")
        models = Cloudflare("models/wine/\n<run_id>/")

    with Cluster("Train workflow (GitHub runner)"):
        pull = GithubActions("pull data\nverify checksum")
        train = Python("train\nquality gate")

    api = Fastapi("serving API")

    dev >> Edge(label="data push") >> datasets
    dev >> Edge(label="git push") >> repo
    repo >> Edge(label="triggers") >> pull
    datasets >> pull >> train
    train >> Edge(label="model +\ntrain manifest") >> models
    models >> Edge(label="newest\ncompatible model") >> api

with diagram("CI", "ci"):
    change = Github("pull request or\npush to main")

    with Cluster("lint-test job"):
        lint = Python("ruff\nlint + format")
        test = Python("pytest")

    with Cluster("docker job"):
        build = Docker("build image")
        model = Python("train\nthrowaway model")
        smoke = Fastapi("smoke test\n/health, /predict")

    change >> lint >> test
    change >> build >> model >> smoke
