# Create the IAM users with AWS CloudShell

CloudShell is a terminal inside the AWS console. It is already signed in as you, so there is nothing to
install or configure. You need to be signed in as an identity that can manage IAM users and policies.

| User | Policy | Purpose |
| --- | --- | --- |
| `mlops-ci-bootstrap` | `bootstrap-user.json` | Run Terraform in `infra/bootstrap` |
| `mlops-ci-caller` | `api-caller.json` | Call the private API (optional) |

GitHub Actions needs no user: it assumes the `mlops-ci-deploy` role that Terraform creates.

## 1. Open CloudShell and upload the policies

1. Sign in to the [AWS console](https://console.aws.amazon.com) and click the CloudShell icon (`>_`) in the
   top bar.
2. Choose **Actions > Upload file** and upload `bootstrap-user.json`. Repeat for `api-caller.json` if you
   want the caller user.
3. Check which account you are in, and that the file arrived:

```sh
aws sts get-caller-identity
ls *.json
```

## 2. Create the setup user

```sh
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)

aws iam create-policy --policy-name mlops-ci-bootstrap --policy-document file://bootstrap-user.json
aws iam create-user --user-name mlops-ci-bootstrap
aws iam attach-user-policy --user-name mlops-ci-bootstrap \
  --policy-arn "arn:aws:iam::$ACCOUNT:policy/mlops-ci-bootstrap"
```

Create its access key. **The secret is shown only this once**, so copy both values now:

```sh
aws iam create-access-key --user-name mlops-ci-bootstrap \
  --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text
```

## 3. Run Terraform on your computer

Fill in `infra/bootstrap/terraform.tfvars` first (see the main README), then from the repository root:

```powershell
# PowerShell; the variables last until you close the window
$env:AWS_ACCESS_KEY_ID = "<first value>"
$env:AWS_SECRET_ACCESS_KEY = "<second value>"
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
```

In bash, use `export AWS_ACCESS_KEY_ID=...` and `export AWS_SECRET_ACCESS_KEY=...` instead.

## 4. Delete the access key

This user can edit IAM roles, so its key is as sensitive as an admin's. Once Terraform has finished, delete
it in CloudShell:

```sh
KEY=$(aws iam list-access-keys --user-name mlops-ci-bootstrap \
  --query 'AccessKeyMetadata[0].AccessKeyId' --output text)
aws iam delete-access-key --user-name mlops-ci-bootstrap --access-key-id "$KEY"
```

To change the setup later, create a new key with the last command of step 2.

## Optional: create an API caller

```sh
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)

aws iam create-policy --policy-name mlops-ci-caller --policy-document file://api-caller.json
aws iam create-user --user-name mlops-ci-caller
aws iam attach-user-policy --user-name mlops-ci-caller \
  --policy-arn "arn:aws:iam::$ACCOUNT:policy/mlops-ci-caller"
aws iam create-access-key --user-name mlops-ci-caller \
  --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text
```

## Update a policy

After editing a JSON file, upload it again and publish it as the new default version:

```sh
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)

aws iam create-policy-version --policy-arn "arn:aws:iam::$ACCOUNT:policy/mlops-ci-bootstrap" \
  --policy-document file://bootstrap-user.json --set-as-default
```

AWS keeps at most five versions of a policy. If you reach the limit, delete an old one with
`aws iam delete-policy-version`.

## Remove a user

Run `terraform destroy` first if you want the infrastructure gone too, because it needs this user. Then set
`NAME` to `mlops-ci-bootstrap` or `mlops-ci-caller`:

```sh
NAME=mlops-ci-bootstrap
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:iam::$ACCOUNT:policy/$NAME"

for key in $(aws iam list-access-keys --user-name "$NAME" --query 'AccessKeyMetadata[].AccessKeyId' --output text); do
  aws iam delete-access-key --user-name "$NAME" --access-key-id "$key"
done
aws iam detach-user-policy --user-name "$NAME" --policy-arn "$ARN"
aws iam delete-user --user-name "$NAME"

for version in $(aws iam list-policy-versions --policy-arn "$ARN" --query 'Versions[?!IsDefaultVersion].VersionId' --output text); do
  aws iam delete-policy-version --policy-arn "$ARN" --version-id "$version"
done
aws iam delete-policy --policy-arn "$ARN"
```

## If something goes wrong

| Message | Cause |
| --- | --- |
| `Unable to load paramfile file://...` | The file is not in CloudShell's current folder. Upload it, then run `cd ~`. |
| `EntityAlreadyExists` | It was created earlier. Skip that command, or use *Update a policy*. |
| `AccessDenied` on an `iam:` action | Your console identity cannot manage IAM. Ask an account administrator. |
| `InvalidClientTokenId` from Terraform | A new key can take a few seconds to work. Otherwise it was copied wrongly or deleted. |
