# mlops-ci

A minimal MLOps loop: GitHub Actions runners do the training, Cloudflare R2 stores data and models,
and AWS Lambda serves predictions.
The model is a scikit-learn logistic regression on the wine dataset (178 rows), which trains in
seconds on a CPU.

![A push to main triggers the Train workflow, which reads data from R2 and writes models to R2; on success the Deploy workflow embeds the newest compatible model in a Lambda function](docs/pipeline.png)

- **Data manifest** (`data/manifest.json`, in git): which dataset version to train on.
- **Train manifest** (in R2, beside each model): git commit, params, metrics, checksums, and what the
  model requires from a server.
- **Latest manifest** (`models/wine/latest.json` in R2): copy of the last published train manifest.

## Setup

1. Create an R2 bucket and an API token with Object Read & Write.
2. Copy `.env.example` to `.env` and fill it in.
3. Add the same four `R2_*` values as GitHub repository secrets (Settings > Secrets and variables > Actions).
4. Upload the dataset **before the first push to `main`**, or the Train workflow has nothing to pull:

```sh
uv sync
uv run --env-file .env python src/cli/push_dataset.py
```

## Everyday use

| Goal | How |
| --- | --- |
| Change hyperparameters | Edit `params.toml`, push to `main` |
| Change the data | Edit `data/wine.csv`, then `uv run --env-file .env python src/cli/push_dataset.py --git-push` |
| Test the loop with a new dataset version | `uv run --env-file .env python src/cli/push_dataset.py --variant 7 --git-push` (any new seed) |
| Train locally without R2 | `uv run python -m mlops_ci.data make`, then `uv run python -m mlops_ci.train` |
| Download the latest model | `uv run --env-file .env python src/cli/pull_model.py` (replaces `artifacts/`) |
| Serve locally | `uv run uvicorn mlops_ci.serve:app` |
| Lint and test | `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest` |

Serve the newest compatible model from R2 in Docker:

```sh
docker build -t mlops-ci .
docker run --rm -p 8000:8000 --env-file .env mlops-ci
curl localhost:8000/predict -H 'content-type: application/json' -d @tests/sample.json
```

The API loads its model at startup, so restart it to pick up a new one. A model in `artifacts/`
takes priority over R2; delete that folder to serve the published model locally.

## Models and servers are versioned separately

A running server is often older than the newest model. Each model's manifest lists what it requires
and each server knows what it supports, so at startup a server walks the published models from
newest to oldest and loads the first one that fits:

| Check | Server skips the model when |
| --- | --- |
| Contract version | its inputs or outputs changed meaning in a way this server does not support |
| Input features | it needs a feature this server's API does not accept |
| scikit-learn | it was saved by a different minor version, so loading it is unsafe |
| Version cap | it is newer than `MODEL_MAX_RUN_ID`, if set (inclusive; use a full run id) |

This is why servers do not simply load `latest.json`: the latest model may not suit an older server.
The rules are in `src/mlops_ci/contract.py`. Skipped models and the reason are logged. To roll back,
restart the server with `-e MODEL_MAX_RUN_ID=<last good run id>`. After a scikit-learn upgrade, let the
Train workflow publish a model before deploying the new server, or it will find none it can load.

For a breaking change, first deploy servers with `SUPPORTED_CONTRACTS = {1, 2}` in `serve.py`, then
bump `CONTRACT_VERSION`. Servers that were not upgraded stay on their last compatible model.

## Deploy to AWS Lambda

![The Deploy workflow pulls the newest compatible model, builds an image containing it, smoke-tests it, pushes it to ECR and updates the Lambda function with Terraform](docs/cd.png)

The Lambda image contains both the API and one model, so the function needs no R2 access and each
deployment is a fixed pair of code and model. A new model means a new deployment, which the Deploy
workflow does by itself after each successful training run.

The AWS infrastructure is Terraform, in two parts:

![You apply infra/bootstrap once with Terraform, creating the image repository, roles and log group; the Deploy workflow then uses the deploy role through OIDC](docs/bootstrap.png)

| Folder | Contents | Applied by | State |
| --- | --- | --- | --- |
| `infra/bootstrap` | ECR repository, log group, IAM roles, GitHub OIDC trust | You, once | Local file |
| `infra/app` | Lambda function and its URL | Deploy workflow, every release | `terraform/app.tfstate` in R2 |

Sample IAM policies, usable as they are. [Create the users with AWS CloudShell](infra/iam/README.md)
walks through it step by step.

| Policy | Give it to |
| --- | --- |
| `infra/iam/bootstrap-user.json` | The user who applies `infra/bootstrap`. It can edit IAM roles, so treat it as an admin and remove its access key after setup. |
| `infra/iam/api-caller.json` | Users or services that call the private API |

The Deploy workflow needs no IAM user: it assumes the `mlops-ci-deploy` role.

One-time setup, with [Terraform](https://developer.hashicorp.com/terraform/install) installed and that
user's credentials in your shell:

1. Push to `main`. The Deploy workflow notices AWS is not connected and prints your `github_repo` value
   in its run summary.
2. Copy `infra/bootstrap/terraform.tfvars.example` to `terraform.tfvars` in the same folder, fill it in, then:

   ```sh
   terraform -chdir=infra/bootstrap init
   terraform -chdir=infra/bootstrap apply
   ```

3. Copy the two outputs, `AWS_ROLE_ARN` and `AWS_REGION`, to GitHub repository **variables** (not secrets).
4. Run the Deploy workflow from the Actions tab.

Keep `infra/bootstrap/terraform.tfstate`: Terraform needs it to change or destroy these resources later.

The function URL is printed in the Deploy run summary (`API_URL` below). It only accepts AWS-signed
requests by default:

```sh
curl "${API_URL%/}/predict" --aws-sigv4 "aws:amz:$AWS_REGION:lambda" --user "$AWS_ACCESS_KEY_ID:$AWS_SECRET_ACCESS_KEY" \
  -H 'content-type: application/json' -d @tests/sample.json
```

With temporary credentials, also send `-H "x-amz-security-token: $AWS_SESSION_TOKEN"`. To let anyone
call it, set the repository variable `LAMBDA_PUBLIC` to `true` and redeploy.

To roll back, run the Deploy workflow by hand with `max_run_id` set to the last good model. The next
automatic deployment picks the newest model again.

### Tear down AWS

The order matters: the first step uses a role that the third step deletes.

1. Run the **Destroy** workflow from the Actions tab and type `destroy`. It removes the Lambda function.
2. Delete the repository variable `AWS_ROLE_ARN`, so later training runs do not try to deploy.
3. With the setup user's credentials in your shell, remove everything else:

   ```sh
   terraform -chdir=infra/bootstrap destroy
   ```

4. Remove the IAM users: see [Remove a user](infra/iam/README.md#remove-a-user).

Datasets and models in R2 are not affected.

## Workflows

![CI runs two parallel jobs: lint and test, and Docker build with a smoke test](docs/ci.png)

- **CI** (`ci.yml`), on PRs and `main`: lint, test, build both images, smoke-test the API and
  validate the Terraform. Uses no secrets.
- **Train** (`train.yml`), on `main` when data, params, training code or dependencies change, or by
  hand: fails without publishing if accuracy is below `min_accuracy`.
  The model and manifest are also attached to the run as a GitHub artifact for 14 days, even if the
  accuracy check fails. Servers only ever load models from R2.
- **Deploy** (`deploy.yml`), after a successful Train run, when serving code changes on `main`, or by hand:
  build an image with the model inside, smoke-test it, and update the Lambda function.
- **Destroy** (`destroy.yml`), by hand only: delete the Lambda function.

The diagrams are generated by `python docs/render_diagrams.py` (needs Graphviz and the `diagrams` package).
