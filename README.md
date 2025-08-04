# Metainvenio

## Develop with Claude

- use VSCode devcontainer and run Claude in a sandboxed environment
- build and run the devcontainer Docker image
- run a shell: `docker exec -it <container-name> bash`
- go to the project folder
- run `IS_SANDBOX=1 claude --dangerously-skip-permissions`
