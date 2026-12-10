# Organization-wide GitHub access for Argo CD

Use an organization-owned GitHub App and a single Argo CD repository credential template. An SSH deploy key belongs to one repository and cannot be reused as the deploy key of other repositories. A GitHub App installation can cover all organization repositories with read-only Contents permission and without using a personal access token.

## One-time GitHub setup

1. Open https://github.com/organizations/ryanyychen-home/settings/apps/new as an organization owner.
2. Name the App `ryanyychen-home-argocd` (GitHub App names must be globally unique).
3. Set Homepage URL to `https://argocd.uuchen.dev`.
4. Leave callback/user-authorization settings unused, and uncheck Webhook **Active**. Argo CD polls Git and does not need webhooks for repository authentication.
5. Under Repository permissions, set **Contents: Read-only**. GitHub automatically requires read-only Metadata. Leave other permissions unset.
6. Choose **Only on this account** for where the App can be installed, and create it.
7. Record its **App ID**. Under Private keys, generate a private key and save the downloaded PEM file outside any Git repository. Do not paste it into chat.
8. Open **Install App**, select `ryanyychen-home`, choose **All repositories**, review the read-only permission grant, and install. This covers existing and future repositories in the organization.
9. Record the **installation ID** from the installation settings URL: `/settings/installations/NUMBER`. This is different from the App ID and Client ID.

## Cluster configuration

From the `k3s-server` directory, run:

```powershell
./scripts/Set-ArgoGitHubApp.ps1 -AppId YOUR_APP_ID -InstallationId YOUR_INSTALLATION_ID -PrivateKeyPath 'C:/path/to/downloaded.private-key.pem' -Kubeconfig "$HOME/.kube/ovhcloud.yaml" -KubeContext ovhcloud
```

The script defaults to the OVH Cloud kubeconfig and context. Keep the SSH API forward running as described in the [operations guide](../environments/ovhcloud/README.md). It reads the PEM locally and applies an `argocd` Secret labeled `argocd.argoproj.io/secret-type: repo-creds`. Its URL prefix is `https://github.com/ryanyychen-home/`, so Argo CD reuses it for matching repository URLs. The private key stays outside Git. The template grants repository authentication, not Kubernetes permissions or automatic creation of Argo CD Applications.

Use HTTPS repository URLs, such as `https://github.com/ryanyychen-home/mahjong-tracker.git`. A matching repository-specific credential takes precedence over the template; inspect existing credentials before removing an obsolete one.

Production Applications belong in `environments/ovhcloud/apps/`; start with the [workload template](../templates/application.yaml.example). Commit and push the manifest, then check that the application reaches Synced / Healthy. Mahjong is already configured in `environments/ovhcloud/apps/mahjong-tracker.yaml` and separately requires `mahjong-admin` in namespace `mahjong-tracker`, with a `password` key containing at least 12 characters.

## Maintenance

For key rotation, generate another App private key, rerun the setup script, verify repository access, and then revoke the old key in GitHub. Keep at least one working key during rotation. With the App approach, enabling organization deploy keys is optional; this integration does not use them.

Sources: [Argo CD private repositories](https://argo-cd.readthedocs.io/en/stable/user-guide/private-repositories/), [Argo CD credential templates](https://argo-cd.readthedocs.io/en/stable/operator-manual/declarative-setup/), [Register a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app), [Install your own GitHub App](https://docs.github.com/en/apps/using-github-apps/installing-your-own-github-app).
