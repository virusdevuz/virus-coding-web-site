"""English translations for the fullstack seed curriculum."""

TRANSLATIONS = {
    "fullstack-asoslari-va-web-arxitekturasi": {
        "title": "Full Stack Foundations & Web Architecture",
        "subtitle": "Frontend, backend, API and deployment flow",
        "description": "Learn how a full stack developer works across the complete flow from browser to server and database, and how to structure a project.",
        "lessons": [
            {
                "title": "Full stack roles and workflow",
                "summary": "Review the responsibilities of frontend, backend and DevOps and how work flows through a project.",
                "points": [
                    "Frontend builds the user interface and the browser experience",
                    "Backend manages APIs, business logic and data persistence",
                    "DevOps automates build, deployment and monitoring processes",
                ],
                "mistake": "Mixing frontend and backend responsibilities and leaving validation on one side only",
            },
            {
                "title": "Frontend–backend communication: HTTP and JSON",
                "summary": "Learn how the browser sends requests to an API, handles status codes and works with JSON responses.",
                "points": [
                    "REST requests consist of a method, URL, headers and body",
                    "Distinguish 2xx success, 4xx client errors and 5xx server errors",
                    "JSON is the standard text format for API data exchange",
                ],
                "mistake": "Showing every error with the same generic message",
            },
            {
                "title": "Project structure and environment settings",
                "summary": "Explore monorepo or separate folders, environment variables and secure configuration management.",
                "points": [
                    "Separate frontend, backend and shared code into clear folders",
                    "Ignore .env files in git and use a secret manager in production",
                    "Use separate configuration for development and build modes",
                ],
                "mistake": "Embedding secret keys directly inside the frontend bundle",
            },
            {
                "title": "Browser DevTools and API debugging",
                "summary": "Use Network, Console and Application panels to inspect requests and diagnose errors.",
                "points": [
                    "The Network tab shows request and response headers",
                    "Console errors reveal the source of an issue through stack traces",
                    "The Application tab lets you inspect cookies and localStorage state",
                ],
                "mistake": "Debugging only with console.log and ignoring network errors",
            },
            {
                "title": "Deploying your first full stack project",
                "summary": "Walk through placing the frontend build, backend service and database into one environment.",
                "points": [
                    "Serve the frontend static build through Nginx or a CDN",
                    "Start the backend process with a health endpoint and environment variables",
                    "Run smoke tests and log monitoring after deployment",
                ],
                "mistake": "Skipping health endpoint and migration checks after deployment",
            },
        ],
    },
    "ui-ux-va-komponent-dizayni": {
        "title": "UI/UX & Component Design Foundations",
        "subtitle": "Design tokens, responsive layouts and reusable components",
        "description": "Learn to create user-centered interfaces, design systems and turn components into maintainable code.",
        "lessons": [
            {
                "title": "Design tokens and design systems",
                "summary": "Manage colors, spacing, radius and shadows through centralized tokens.",
                "points": [
                    "Tokens keep colors and sizes consistent across the whole app",
                    "CSS custom properties and Tailwind theme read from one source",
                    "Dark and light themes switch through token overrides",
                ],
                "mistake": "Hardcoding color and spacing values repeatedly in every component",
            },
            {
                "title": "Typography, spacing and visual hierarchy",
                "summary": "Build readable pages with type scales, line height and consistent spacing.",
                "points": [
                    "Two or three font sizes per page preserve visual hierarchy",
                    "An 8px spacing system keeps layouts orderly",
                    "Contrast and line height improve readability",
                ],
                "mistake": "Highlighting every element with the same large size and color",
            },
            {
                "title": "Component states and reuse",
                "summary": "Design default, hover, focus, disabled and error states for buttons, inputs and cards.",
                "points": [
                    "Every interactive component must have a visible keyboard focus state",
                    "Plan loading, empty and error states in advance",
                    "Configurable props make components easy to reuse",
                ],
                "mistake": "Drawing only the default state and forgetting error and disabled states",
            },
            {
                "title": "Responsive and accessible interfaces",
                "summary": "Apply mobile-first design, fluid layouts and accessibility requirements at component level.",
                "points": [
                    "Mobile-first CSS grows from small screens to larger viewports",
                    "Semantic elements and labels are required for screen readers",
                    "Color contrast and focus visibility must meet WCAG requirements",
                ],
                "mistake": "Testing only on desktop and fixing mobile layouts later",
            },
            {
                "title": "Turning Figma designs into code",
                "summary": "Convert Figma mockups into HTML/CSS with components, tokens and precise measurements.",
                "points": [
                    "Mapping spacing and colors to tokens keeps code consistent with the design",
                    "Treat designs as flexible layouts rather than fixed pixels",
                    "Test every component for accessibility and responsiveness",
                ],
                "mistake": "Copying layouts with absolute positioning and losing responsive behavior",
            },
        ],
    },
    "api-va-json-bilan-tanishuv": {
        "title": "Practical Introduction to APIs & JSON",
        "subtitle": "REST, fetch, JSON schema and auth basics",
        "description": "Learn to send browser requests to APIs, process JSON responses and understand authentication headers.",
        "lessons": [
            {
                "title": "REST API structure",
                "summary": "Explore REST API design through resources, endpoints, HTTP methods and status codes.",
                "points": [
                    "Resources use plural nouns and are addressed through URLs",
                    "Use GET to read, POST to create, PUT/PATCH to update and DELETE to remove",
                    "Status codes communicate success or failure clearly",
                ],
                "mistake": "Doing every operation through a single POST endpoint",
            },
            {
                "title": "JSON and data types",
                "summary": "Learn objects, arrays, strings, numbers, booleans, null and JSON validation.",
                "points": [
                    "JSON keys are always wrapped in double quotes",
                    "API responses usually arrive as objects or arrays",
                    "Validate response shapes against a schema",
                ],
                "mistake": "Using JSON from the server without validating its shape",
            },
            {
                "title": "Fetch and async requests",
                "summary": "Practice fetch, async/await, loading states and error handling.",
                "points": [
                    "fetch returns a Promise and await lets you wait for the result",
                    "Checking res.ok catches HTTP errors",
                    "try/catch handles network and parsing failures",
                ],
                "mistake": "Sending requests without try/catch and never showing errors to users",
            },
            {
                "title": "Authentication headers",
                "summary": "Learn the differences between Bearer tokens, API keys and cookie-based authentication.",
                "points": [
                    "Send Authorization: Bearer <token> to protected endpoints",
                    "Passing tokens in URL query strings leaks them into logs",
                    "Cookie authentication requires separate CSRF protection",
                ],
                "mistake": "Putting tokens in URLs or logging them with console.log",
            },
            {
                "title": "Errors, loading and retry strategy",
                "summary": "Learn clear error messages, skeletons and retry logic for users.",
                "points": [
                    "Show a skeleton or spinner while loading",
                    "4xx errors belong to user input while 5xx errors belong to the server",
                    "Use bounded retries with exponential backoff",
                ],
                "mistake": "Sending unlimited automatic retries when a request fails",
            },
        ],
    },
    "react-va-node-fullstack-ilova": {
        "title": "React + Node.js Full Stack Application",
        "subtitle": "Frontend, Express API, auth and file uploads",
        "description": "Combine a React frontend with a Node.js/Express backend to build a complete app with auth, CRUD and file uploads.",
        "lessons": [
            {
                "title": "Connecting frontend and backend projects",
                "summary": "Connect a Vite React app to an Express API through a dev proxy and environment variables.",
                "points": [
                    "In development, Vite proxy forwards /api requests to the backend",
                    "The production build is served as separate static files",
                    "Manage the API URL with an environment variable",
                ],
                "mistake": "Hardcoding the API address inside components",
            },
            {
                "title": "Fetching data with REST API and React Query",
                "summary": "Manage server state, caching, invalidation and optimistic updates with React Query.",
                "points": [
                    "Keep server state separate from global client state",
                    "queryKey controls cache identity and invalidation",
                    "Invalidate related queries after mutations",
                ],
                "mistake": "Storing all API data manually inside useEffect and useState",
            },
            {
                "title": "Forms, validation and auth flow",
                "summary": "Build register/login forms, client and server validation, and protected routes.",
                "points": [
                    "Server validation is mandatory; client validation is for UX",
                    "On successful login store a token or an httpOnly cookie",
                    "Protect routes based on the current user state",
                ],
                "mistake": "Leaving form validation only on the frontend",
            },
            {
                "title": "File uploads and static assets",
                "summary": "Handle multipart uploads, file size validation and image URLs.",
                "points": [
                    "Validate file type and size on the server too",
                    "Send multipart requests with FormData",
                    "Store uploaded files in a separate secure directory",
                ],
                "mistake": "Trusting file extensions without verifying MIME types",
            },
            {
                "title": "Error handling, testing and deployment",
                "summary": "Learn centralized error middleware, API tests and deploying frontend and backend together.",
                "points": [
                    "Return backend errors in one consistent JSON shape",
                    "Cover critical API endpoints and auth flows with tests",
                    "Run build, migrations and health checks in sequence during deploy",
                ],
                "mistake": "Exposing full error details to production users",
            },
        ],
    },
    "django-va-react-integratsiya": {
        "title": "Django + React Integration",
        "subtitle": "DRF API, JWT auth, React Router and production build",
        "description": "Connect a Django REST Framework backend with React and learn auth, CRUD, pagination and production serving.",
        "lessons": [
            {
                "title": "Django REST API and CORS configuration",
                "summary": "Configure serializers, ViewSets and allowed origins.",
                "points": [
                    "Serializers validate data between models and API representations",
                    "Allow CORS only for explicit frontend domains",
                    "Centralize pagination and filtering in the backend",
                ],
                "mistake": "Leaving CORS_ALLOW_ALL_ORIGINS open in production",
            },
            {
                "title": "Token and JWT authentication",
                "summary": "Learn access/refresh token flows, token refresh and permission classes.",
                "points": [
                    "Access tokens are short-lived while refresh tokens live longer",
                    "Apply IsAuthenticated or custom permissions to endpoints",
                    "Refresh tokens through a frontend interceptor",
                ],
                "mistake": "Storing access tokens in localStorage indefinitely",
            },
            {
                "title": "React Router and protected pages",
                "summary": "Organize public, auth and protected routes with layouts and loaders.",
                "points": [
                    "Layout components share navigation across routes",
                    "Protected routes check the user session",
                    "Render 404 and error pages as dedicated routes",
                ],
                "mistake": "Relying only on frontend checks for protected pages",
            },
            {
                "title": "CRUD, filtering and pagination",
                "summary": "Align listing, search, filtering and pagination across frontend and backend.",
                "points": [
                    "Keep query parameters in the URL so page links are shareable",
                    "Backend pagination responses include count, next and results",
                    "Rollback optimistic updates when a request fails",
                ],
                "mistake": "Loading all records in one request and paginating in the frontend",
            },
            {
                "title": "Production build, Nginx and static files",
                "summary": "Serve the React build through Django or Nginx and run the API under the same domain.",
                "points": [
                    "Serve React build files through static hosting or Nginx",
                    "Proxy /api requests to the backend",
                    "SPA fallback rewrites unknown paths to index.html",
                ],
                "mistake": "Splitting API and frontend across domains and causing CORS and cookie issues",
            },
        ],
    },
    "postgresql-va-prisma-orm": {
        "title": "PostgreSQL & Prisma ORM",
        "subtitle": "Relational modeling, migrations, transactions and performance",
        "description": "Work with PostgreSQL, manage schemas and migrations with Prisma ORM and write efficient queries.",
        "lessons": [
            {
                "title": "Relational modeling and normal forms",
                "summary": "Review tables, keys, relationships and normalization basics.",
                "points": [
                    "A primary key uniquely identifies each row",
                    "Foreign keys enforce relationships between tables",
                    "Normalization reduces data duplication",
                ],
                "mistake": "Storing multiple values as comma-separated text in one column",
            },
            {
                "title": "Prisma schema and migrations",
                "summary": "Define models, relations and enums in Prisma schema and manage migrations.",
                "points": [
                    "schema.prisma is the single source of truth for the data model",
                    "prisma migrate dev creates and applies a new migration",
                    "The generated client provides type-safe queries",
                ],
                "mistake": "Applying schema changes manually to production without migrations",
            },
            {
                "title": "CRUD, relations and include queries",
                "summary": "Practice creating, reading, loading relations and updating data with Prisma Client.",
                "points": [
                    "findMany, findUnique and create are the core methods",
                    "include or select loads only the required fields and relations",
                    "where and orderBy filter and order results precisely",
                ],
                "mistake": "Always selecting every column and loading unnecessary data",
            },
            {
                "title": "Transactions and the N+1 problem",
                "summary": "Learn atomic operations, interactive transactions and avoiding redundant queries.",
                "points": [
                    "Use transactions when multiple writes depend on each other",
                    "Issuing a separate query inside a loop causes the N+1 problem",
                    "Bulk create or include reduces the number of queries",
                ],
                "mistake": "Sending a separate database query for every item inside a loop",
            },
            {
                "title": "Seeding, backups and query monitoring",
                "summary": "Learn initial data, backups and analyzing slow queries.",
                "points": [
                    "A seed script brings development and test environments to a known state",
                    "pg_dump and automated backups protect against data loss",
                    "pg_stat_statements helps identify slow queries",
                ],
                "mistake": "Running seed or truncate commands against a production database",
            },
        ],
    },
    "mikroservislar-va-api-gateway": {
        "title": "Microservices & API Gateway",
        "subtitle": "Service boundaries, events, tracing and graceful degradation",
        "description": "Learn migration from monolith to microservices, API gateways, inter-service communication and observability at a professional level.",
        "lessons": [
            {
                "title": "Moving from monolith to microservices",
                "summary": "Split service boundaries by business domain and evaluate when a monolith is enough.",
                "points": [
                    "Each service should own one business capability",
                    "Microservices add complexity; a monolith is often the right starting point",
                    "Each service owns its data independently",
                ],
                "mistake": "Splitting a small team into too many microservices without a clear reason",
            },
            {
                "title": "API Gateway and routing",
                "summary": "Learn a single entry point, authentication, rate limiting and forwarding to services.",
                "points": [
                    "The gateway exposes a single API address to clients",
                    "Routing and versioning hide internal service changes",
                    "Rate limiting and request logging happen centrally",
                ],
                "mistake": "Putting business logic into the gateway until it becomes a new monolith",
            },
            {
                "title": "Service-to-service communication: REST and events",
                "summary": "Compare synchronous REST calls, message queues and event-driven communication.",
                "points": [
                    "Synchronous calls are simple but fail when a downstream service is unavailable",
                    "Events and queues decouple services temporarily",
                    "Idempotent consumers are essential when redelivering messages",
                ],
                "mistake": "Building every service dependency as a synchronous chain",
            },
            {
                "title": "Centralized auth and rate limiting",
                "summary": "Learn token verification, service trust and propagating user context.",
                "points": [
                    "The gateway verifies tokens and forwards trusted headers to services",
                    "Services accept signed internal context instead of raw tokens",
                    "Rate limits apply per user, IP and endpoint",
                ],
                "mistake": "Exposing internal services without protection and trusting only the gateway",
            },
            {
                "title": "Monitoring, tracing and graceful degradation",
                "summary": "Improve resilience with distributed tracing, health checks, retries and circuit breakers.",
                "points": [
                    "A correlation ID lets you trace a request across services",
                    "A circuit breaker temporarily stops calls after repeated failures",
                    "Health and readiness endpoints report status to the orchestrator",
                ],
                "mistake": "Retrying endlessly and overloading the whole system during an outage",
            },
        ],
    },
    "devops-ci-cd-docker-kubernetes": {
        "title": "DevOps: CI/CD, Docker & Kubernetes",
        "subtitle": "Automated pipelines, containers, secrets and zero-downtime deployment",
        "description": "Learn to test code, containerize it, deploy to Kubernetes and ship safely with zero-downtime releases.",
        "lessons": [
            {
                "title": "CI/CD pipelines and GitHub Actions",
                "summary": "Automate lint, tests, build and image creation on every push and PR.",
                "points": [
                    "CI automatically checks every change and prevents regressions",
                    "Pipeline stages should be fast and deterministic",
                    "Branch protection blocks merges without a green CI run",
                ],
                "mistake": "Running tests manually only and postponing CI configuration",
            },
            {
                "title": "Docker images and Compose",
                "summary": "Learn multi-stage builds, small images and connecting services with Compose.",
                "points": [
                    "A multi-stage build significantly reduces the final image size",
                    "Layer ordering determines cache efficiency",
                    "Compose brings up identical services locally and in tests",
                ],
                "mistake": "Copying .env files, git history or test files into the image",
            },
            {
                "title": "Kubernetes fundamentals",
                "summary": "Explore Pods, Deployments, Services, ConfigMaps and Ingress with a practical example.",
                "points": [
                    "A Deployment manages replicas and the rollout strategy",
                    "A Service provides a stable network address for Pods",
                    "ConfigMaps and Secrets separate configuration from the image",
                ],
                "mistake": "Writing secret values into ConfigMaps or the git repository",
            },
            {
                "title": "Secrets and environment management",
                "summary": "Learn rotation, least privilege and separating secrets across environments.",
                "points": [
                    "Production secrets live in a dedicated vault or platform secret store",
                    "Keys are rotated regularly and have minimal permissions",
                    "Development, staging and production configurations are separated",
                ],
                "mistake": "Reusing the same secret across all environments",
            },
            {
                "title": "Blue-green and zero-downtime deployment",
                "summary": "Test new versions and switch traffic safely with rollback support.",
                "points": [
                    "A readiness probe prevents traffic from reaching Pods that are not ready",
                    "Rolling updates or blue-green deployments reduce downtime",
                    "Backward-compatible migrations make rollback safe",
                ],
                "mistake": "Updating all instances at once without verification",
            },
        ],
    },
    "fullstack-performance-caching-scalability": {
        "title": "Full Stack Performance, Caching & Scalability",
        "subtitle": "Core Web Vitals, Redis, CDN, queues and load testing",
        "description": "Find frontend and backend bottlenecks, apply caching, queues and build architecture that scales under load.",
        "lessons": [
            {
                "title": "Performance budgets and measurement",
                "summary": "Evaluate Core Web Vitals, server latency and user experience with real measurements.",
                "points": [
                    "LCP, INP and CLS are the primary frontend experience metrics",
                    "p95 and p99 latency matter more than averages",
                    "Performance budgets prevent regressions",
                ],
                "mistake": "Making performance decisions based only on a fast local machine",
            },
            {
                "title": "Caching strategies: HTTP, CDN and Redis",
                "summary": "Compare browser caching, CDN, application cache and invalidation strategies.",
                "points": [
                    "Cache-Control and ETag reduce repeated requests",
                    "A CDN brings static and cacheable responses closer to users",
                    "Redis stores frequently read data at the application layer",
                ],
                "mistake": "Forgetting to invalidate the cache when data changes",
            },
            {
                "title": "Background jobs and queues",
                "summary": "Use Celery or BullMQ to move long-running work out of HTTP requests.",
                "points": [
                    "Offload email, reports and media processing to background workers",
                    "Queue tasks must be idempotent",
                    "Retries and dead-letter queues handle failures",
                ],
                "mistake": "Running long-running work synchronously inside an HTTP request",
            },
            {
                "title": "Database optimization and N+1",
                "summary": "Analyze indexes, query plans, connection pools and the N+1 problem in practice.",
                "points": [
                    "Add indexes to columns used frequently in filters and joins",
                    "EXPLAIN ANALYZE reveals the real cause of a slow query",
                    "select_related, prefetch_related or joins eliminate N+1 queries",
                ],
                "mistake": "Caching a slow query without analyzing it first",
            },
            {
                "title": "Load testing, autoscaling and monitoring",
                "summary": "Ensure system stability with load tests, horizontal scaling and alerting.",
                "points": [
                    "Load tests should resemble real user scenarios",
                    "Stateless services scale horizontally easily",
                    "Alerts signal issues before users are affected",
                ],
                "mistake": "Running high-load tests against production without prior warning",
            },
        ],
    },
    "saas-multitenant-arxitektura-xavfsizlik": {
        "title": "SaaS Multi-tenant Architecture & Security",
        "subtitle": "Tenant isolation, RBAC, subscriptions, audit and incident response",
        "description": "Design a multi-tenant SaaS platform and learn tenant isolation, permissions, billing and security.",
        "lessons": [
            {
                "title": "Multi-tenancy models",
                "summary": "Compare shared database, schema-per-tenant and database-per-tenant approaches.",
                "points": [
                    "A shared database is cheap but every query must filter by tenant_id",
                    "Schema or dedicated databases increase isolation but raise operational cost",
                    "Choose based on customer size, compliance and budget",
                ],
                "mistake": "Showing another customer's data through a query missing a tenant filter",
            },
            {
                "title": "RBAC and tenant isolation",
                "summary": "Strengthen isolation with role-based permissions, middleware and row-level security.",
                "points": [
                    "Permissions must be checked at both role and resource level",
                    "Tenant middleware establishes tenant context at the start of a request",
                    "PostgreSQL RLS acts as an extra defense layer",
                ],
                "mistake": "Checking roles only in the frontend and leaving the backend open",
            },
            {
                "title": "Subscription and payment integration",
                "summary": "Learn plans, trials, webhooks and payment state management safely.",
                "points": [
                    "Payment webhooks must be verified by signature",
                    "An idempotency key prevents duplicate payments",
                    "Plan limits must be enforced on the backend",
                ],
                "mistake": "Activating a subscription based only on a frontend success message",
            },
            {
                "title": "Audit logs, backups and compliance",
                "summary": "Track who changed what, manage data retention and verify backups.",
                "points": [
                    "An audit log stores important actions in an immutable history",
                    "Backups are restored regularly in drills",
                    "Follow personal data policies and retention requirements",
                ],
                "mistake": "Storing audit logs in a table users can modify",
            },
            {
                "title": "Incident response and observability",
                "summary": "Set up alerts, runbooks and postmortems for security incidents.",
                "points": [
                    "Monitoring, structured logs and traces help detect incidents quickly",
                    "A runbook defines ownership and response steps in advance",
                    "A postmortem finds systemic causes and prevents recurrence",
                ],
                "mistake": "Clearing or hiding logs after an incident",
            },
        ],
    },
}
