# environments/dev

Operator-managed composition of the shared modules against the local Floci
emulator: one S3 bucket + one VPC named with the `name_prefix` variable.

```powershell
$env:TF_PLUGIN_CACHE_DIR = "$env:TEMP\cloud-provision-tf-plugin-cache"
terraform -chdir=infrastructure/terraform/environments/dev init
terraform -chdir=infrastructure/terraform/environments/dev plan
terraform -chdir=infrastructure/terraform/environments/dev apply
```

The portal itself does **not** use this environment root: the executor
renders a per-request root module that sources one library module (see
`modules/README.md`). This environment exists for operator workflows and as
a composition example. State is local (`terraform.tfstate`, gitignored);
remote state belongs to a later hardening stage.
