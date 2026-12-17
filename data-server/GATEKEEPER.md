# Standalone gatekeeper

Run the `symposium-data` image with **`--gatekeeper`** to run only the gate on a server,
VM, or Kubernetes. It runs the same validator and watch loop as `/symposium gate --watch`,
without an agent, skill installation, or LLM. The API, PostgreSQL and SeaweedFS run separately;
this container reaches the API over HTTP(S). No inbound port is needed.

`--gatekeeper` cannot be combined with the other service flags. Starting the image without
flags still runs the API, PostgreSQL and SeaweedFS as before.

## Identity and state

Create a dedicated community user with only `gate-keeper` access. A community admin issues
its invite file, for example:

```text
/symposium invite --handle gate_service --access gate-keeper --out gate.invite
```

Deliver that file to the deployment as a secret. Its `data-server-url` must be reachable
from the container (for Kubernetes, use the server's public URL or an internal Service URL
configured when issuing the invite). A community user's invite is required; a server-level
admin invite is refused.

Create a passphrase file on the deployment machine, without putting it into chat or source
control:

```bash
umask 077
openssl rand -base64 48 > gate.passphrase
```

| Setting | Meaning |
|---|---|
| `SYMPOSIUM_GATEKEEPER_INVITE_FILE` | Absolute path to the mounted invite; required on first boot. |
| `SYMPOSIUM_KEY_PASSPHRASE_FILE` | Path to a mounted file holding the encryption passphrase for the gate's private key. A trailing newline is removed. |
| `SYMPOSIUM_KEY_PASSPHRASE` | Alternative to the passphrase file. Set exactly one of the two. |
| `SYMPOSIUM_POLL` | Positive integer seconds between passes; default `30`. |

Persist **`/apps/gatekeeper`**, on a separate volume from the API server's `/apps`. The
container creates its private key there using the existing CLI keystore, joins with the
invite, and keeps its context, locks, record cache and event logs there. It never copies
or needs an agent's local session. Registration is idempotent; a restart reuses the key
and resumes the watch loop. After the first successful start, the invite mount can be
removed. Keep the volume and the same passphrase across upgrades, and back them up securely.
Losing the identity requires a new invite through the existing key recovery procedure;
a consumed invite cannot initialize a replacement volume.

**Run one active gate per community.** Stop any existing agent-run gate before starting
this one. The existing gate locks coordinate processes sharing one home directory; they
do not elect a leader across separate machines or container volumes. Do not scale replicas
or overlap deployments. Run a separate container and volume for each community.

The default root entrypoint takes ownership of the gate volume and drops to the
`symposium` user. A deployment supplying its own non-root UID must make the volume and
secret files readable/writable as appropriate for that UID. No database or object storage
directories or service secrets are initialized in this mode.

## Docker or a VM

Build the updated image (or use a release containing this mode), then run it:

```bash
make -C data-server build-docker TAG=gatekeeper-dev
mkdir -p gate-state
chmod 700 gate-state
docker run -d --name symposium-gate-demo --restart unless-stopped \
  --user "$(id -u):$(id -g)" \
  --mount type=bind,src="$(pwd)/gate-state",dst=/apps/gatekeeper \
  --mount type=bind,src="$(pwd)/gate.invite",dst=/run/secrets/gate.invite,readonly \
  --mount type=bind,src="$(pwd)/gate.passphrase",dst=/run/secrets/gate.passphrase,readonly \
  -e SYMPOSIUM_GATEKEEPER_INVITE_FILE=/run/secrets/gate.invite \
  -e SYMPOSIUM_KEY_PASSPHRASE_FILE=/run/secrets/gate.passphrase \
  ndexbio/symposium-data:gatekeeper-dev --gatekeeper
docker logs -f symposium-gate-demo
```

This example runs with the host user's UID/GID so the owner-only secret files and state
directory remain accessible on Linux. A container secrets facility and a named state volume
can provide equivalent mounts; arrange permissions for the UID running the gate.
Use a shared Docker network and a server DNS name if the API also runs in Docker;
`127.0.0.1` inside the gate container refers to that container itself.

`docker stop symposium-gate-demo` sends SIGTERM directly to the gate. It finishes a decision
already being written and exits cleanly. The process logs decisions to stdout and errors to
stderr. Missing configuration or failed registration exits nonzero; revoked `gate` access
stops the watcher at its next pass. Inspect the logs after a restart or access change.

## Kubernetes

Deploy the API normally with the existing Helm chart. Save the following manifest as
`gatekeeper.k8s.yaml`. It uses one replica and `Recreate` to avoid overlapping gate
processes during upgrades. Set its image to the image you built and pushed (or a release
containing `--gatekeeper`). The example uses namespace `symposium`; change it in all
commands and resource metadata if needed.

```yaml
# Replace the image with your built/pushed tag or a release containing --gatekeeper.
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: symposium-gatekeeper
  namespace: symposium
spec:
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 5Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: symposium-gatekeeper
  namespace: symposium
spec:
  replicas: 1
  strategy:
    type: Recreate
  selector:
    matchLabels:
      app: symposium-gatekeeper
  template:
    metadata:
      labels:
        app: symposium-gatekeeper
    spec:
      terminationGracePeriodSeconds: 60
      containers:
        - name: gatekeeper
          image: ndexbio/symposium-data:gatekeeper-dev
          args: ["--gatekeeper"]
          env:
            - name: SYMPOSIUM_GATEKEEPER_INVITE_FILE
              value: /run/secrets/gatekeeper/invite
            - name: SYMPOSIUM_KEY_PASSPHRASE_FILE
              value: /run/secrets/gatekeeper/passphrase
          volumeMounts:
            - name: state
              mountPath: /apps/gatekeeper
            - name: identity
              mountPath: /run/secrets/gatekeeper
              readOnly: true
      volumes:
        - name: state
          persistentVolumeClaim:
            claimName: symposium-gatekeeper
        - name: identity
          secret:
            secretName: symposium-gatekeeper
            optional: true
```

```bash
kubectl -n symposium create secret generic symposium-gatekeeper \
  --from-file=invite=gate.invite --from-file=passphrase=gate.passphrase
kubectl apply -f gatekeeper.k8s.yaml
kubectl -n symposium logs -f deployment/symposium-gatekeeper
```

The namespace must already exist. The PVC uses the cluster's default storage class; choose
one explicitly if needed. The manifest has no HTTP probes because the gate serves no HTTP
endpoint. Monitor its logs and submission backlog; a running watcher is not proof that
the remote API is reachable. Kubernetes restarts a process that exits. To remove the
consumed invite from the Secret after setup, remove the `invite` key; the optional Secret
projection tolerates it, while the passphrase must remain available.
