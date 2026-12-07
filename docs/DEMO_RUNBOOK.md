# Scaffold walkthrough

1. Run `make up` from the repository root.
2. Open http://localhost:5173 and confirm that Operations API reads **Connected**.
3. Run `curl http://localhost:8000/health` and confirm the response contains `{"status":"ok"}`.
4. Open http://localhost:5678 to reach the n8n owner setup or sign-in screen.
5. Run `make test` and `docker stats --no-stream` to check the build and memory use.
6. Use `make down` when finished.

The email processing walkthrough will be added with the workflows.
