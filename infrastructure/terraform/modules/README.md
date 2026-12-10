# Terraform module library

Reusable modules consumed by the portal's executor (which copies one module
into a per-run workdir, renders a root `main.tf` with the provider block,
and runs init/plan/apply) and by operator environments under
`infrastructure/terraform/environments/`.

| Module        | Resource(s)                              | Status |
|---------------|------------------------------------------|--------|
| `s3`          | `aws_s3_bucket`                          | executes against Floci (B8 pilot, now library-backed) |
| `vpc`         | `aws_vpc` + internet gateway             | executes/validates against Floci |
| `iam`         | `aws_iam_role`                           | executes/validates against Floci |
| `kms`         | `aws_kms_key`                            | executes/validates against Floci |
| `elasticache` | `aws_elasticache_cluster`                | minimal; apply depends on Floci support |
| `eks`         | `aws_eks_cluster`                        | placeholder: needs `role_arn` + `subnet_ids` in config; Floci EKS is not a real control plane for apply |
| `msk`         | `aws_msk_cluster`                        | placeholder: needs `subnet_ids` in config; apply recorded as failed until brokers can run |

Every module takes `name` (string) and `config` (any, default `{}`) variables
and tags everything `ManagedBy = "cloud-provision"`. The provider block
(region, Floci endpoints) is rendered by the root module that calls these -
modules never declare their own provider.

Validate locally (provider downloads once into the shared plugin cache):

```powershell
$env:TF_PLUGIN_CACHE_DIR = "$env:TEMP\cloud-provision-tf-plugin-cache"
terraform -chdir=infrastructure/terraform/modules/s3 init -backend=false
terraform -chdir=infrastructure/terraform/modules/s3 validate
terraform fmt -check -recursive infrastructure/terraform
```
