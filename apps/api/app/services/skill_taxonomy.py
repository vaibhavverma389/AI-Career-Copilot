import hashlib
import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CanonicalSkill:
    canonical_name: str
    normalized_key: str
    category: str
    aliases: tuple[str, ...]


CANONICAL_SKILLS: tuple[CanonicalSkill, ...] = (
    CanonicalSkill("Python", "python", "language", ("python", "python3", "py")),
    CanonicalSkill("TypeScript", "typescript", "language", ("typescript", "ts")),
    CanonicalSkill("JavaScript", "javascript", "language", ("javascript", "js", "ecmascript", "es6")),
    CanonicalSkill("Java", "java", "language", ("java", "java17", "java21", "jdk")),
    CanonicalSkill("C++", "cpp", "language", ("c++", "cpp", "cplusplus", "cpp17", "cpp20")),
    CanonicalSkill("C", "c_lang", "language", ("c programming", "ansi c")),
    CanonicalSkill("Go", "go", "language", ("golang",)),
    CanonicalSkill("Rust", "rust", "language", ("rust", "rustlang")),
    CanonicalSkill("SQL", "sql", "database", ("sql", "structured query language", "t-sql", "pl/sql")),
    CanonicalSkill("React", "react", "frontend", ("react", "reactjs", "react.js", "react 19", "react 18")),
    CanonicalSkill("Next.js", "nextjs", "frontend", ("next.js", "nextjs")),
    CanonicalSkill("Vue.js", "vuejs", "frontend", ("vue", "vue.js", "vuejs")),
    CanonicalSkill("Tailwind CSS", "tailwind", "frontend", ("tailwind", "tailwindcss", "tailwind css")),
    CanonicalSkill("HTML/CSS", "htmlcss", "frontend", ("html", "css", "html5", "css3")),
    CanonicalSkill("TanStack Query", "tanstack_query", "frontend", ("tanstack query", "react query")),
    CanonicalSkill("Node.js", "nodejs", "backend", ("node.js", "nodejs", "express", "expressjs", "express.js")),
    CanonicalSkill("FastAPI", "fastapi", "backend", ("fastapi", "fast api")),
    CanonicalSkill("Django", "django", "backend", ("django", "drf", "django rest framework")),
    CanonicalSkill("Flask", "flask", "backend", ("flask",)),
    CanonicalSkill("Spring Boot", "springboot", "backend", ("spring boot", "spring-boot", "springboot")),
    CanonicalSkill("REST API", "rest_api", "backend", ("rest api", "rest apis", "restful", "openapi", "swagger")),
    CanonicalSkill("GraphQL", "graphql", "backend", ("graphql", "gql")),
    CanonicalSkill("gRPC", "grpc", "backend", ("grpc", "protobuf", "protocol buffers")),
    CanonicalSkill("PostgreSQL", "postgresql", "database", ("postgresql", "postgres", "psql")),
    CanonicalSkill("pgvector", "pgvector", "database", ("pgvector", "pg_vector", "vector database", "vector db")),
    CanonicalSkill("Redis", "redis", "database", ("redis",)),
    CanonicalSkill("MongoDB", "mongodb", "database", ("mongodb", "mongo")),
    CanonicalSkill("MySQL", "mysql", "database", ("mysql", "mariadb")),
    CanonicalSkill("SQLAlchemy", "sqlalchemy", "backend", ("sqlalchemy", "alembic")),
    CanonicalSkill("Prisma", "prisma", "backend", ("prisma", "prisma orm")),
    CanonicalSkill("Docker", "docker", "devops", ("docker", "dockerfile", "docker compose", "containers")),
    CanonicalSkill("Kubernetes", "kubernetes", "devops", ("kubernetes", "k8s", "helm")),
    CanonicalSkill("Git", "git", "tooling", ("git", "github", "gitlab", "version control")),
    CanonicalSkill("GitHub Actions", "github_actions", "devops", ("github actions", "ci/cd", "cicd", "jenkins")),
    CanonicalSkill("AWS", "aws", "cloud", ("aws", "amazon web services", "ec2", "s3", "lambda", "ecs", "rds")),
    CanonicalSkill("GCP", "gcp", "cloud", ("gcp", "google cloud", "google cloud platform", "cloud run", "bigquery")),
    CanonicalSkill("Azure", "azure", "cloud", ("azure", "microsoft azure")),
    CanonicalSkill("Terraform", "terraform", "devops", ("terraform", "iac", "infrastructure as code")),
    CanonicalSkill("Linux", "linux", "systems", ("linux", "unix", "bash", "shell scripting")),
    CanonicalSkill("Pytest", "pytest", "testing", ("pytest", "unit testing", "unit tests", "automated testing")),
    CanonicalSkill("Jest", "jest", "testing", ("jest", "vitest", "react testing library")),
    CanonicalSkill("Playwright", "playwright", "testing", ("playwright", "cypress", "e2e testing")),
    CanonicalSkill("System Design", "system_design", "architecture", ("system design", "distributed systems", "microservices", "scalability")),
    CanonicalSkill("Data Structures & Algorithms", "dsa", "fundamentals", ("data structures", "algorithms", "dsa", "leetcode")),
    CanonicalSkill("Machine Learning", "machine_learning", "ai_ml", ("machine learning", "scikit-learn", "sklearn", "ml")),
    CanonicalSkill("PyTorch", "pytorch", "ai_ml", ("pytorch", "torch")),
    CanonicalSkill("TensorFlow", "tensorflow", "ai_ml", ("tensorflow", "keras")),
    CanonicalSkill("RAG", "rag", "ai_ml", ("rag", "retrieval augmented generation", "retrieval-augmented generation")),
    CanonicalSkill("LLMs", "llm", "ai_ml", ("llm", "llms", "large language model", "large language models", "genai", "generative ai", "gemini", "openai")),
    CanonicalSkill("Embeddings", "embeddings", "ai_ml", ("embedding", "embeddings", "semantic search", "vector search")),
    CanonicalSkill("Kafka", "kafka", "systems", ("kafka", "apache kafka", "rabbitmq", "message queue", "event streaming")),
    CanonicalSkill("OAuth/JWT", "auth_jwt", "security", ("jwt", "oauth", "oauth2", "oidc", "authentication", "rbac", "row level security", "rls")),
    CanonicalSkill("Supabase", "supabase", "cloud", ("supabase",)),
    CanonicalSkill("Pandas", "pandas", "data", ("pandas", "numpy", "scipy")),
    CanonicalSkill("Airflow", "airflow", "data", ("airflow", "apache airflow", "etl", "dbt")),
    CanonicalSkill("Observability", "observability", "devops", ("prometheus", "grafana", "opentelemetry", "monitoring", "logging")),
    CanonicalSkill("WebSockets", "websockets", "backend", ("websocket", "websockets", "sse", "server-sent events")),
    CanonicalSkill("Pydantic", "pydantic", "backend", ("pydantic",)),
    CanonicalSkill("Zod", "zod", "frontend", ("zod",)),
)

SKILL_BY_KEY: dict[str, CanonicalSkill] = {s.normalized_key: s for s in CANONICAL_SKILLS}

# Alias lookup map for fast normalization.
_ALIAS_TO_SKILL: dict[str, CanonicalSkill] = {}
for _skill in CANONICAL_SKILLS:
    _ALIAS_TO_SKILL[_skill.canonical_name.lower()] = _skill
    _ALIAS_TO_SKILL[_skill.normalized_key] = _skill
    for _alias in _skill.aliases:
        _ALIAS_TO_SKILL[_alias.lower()] = _skill

# Ambiguous short aliases that should only match case-sensitively or with strict word boundaries.
_STRICT_WORD_SKILLS = {"go", "c", "r", "ts", "js", "py", "ml", "ai", "s3"}


def normalize_skill_key(raw_skill: str) -> str:
    cleaned = re.sub(r"\s+", " ", (raw_skill or "").strip().lower())
    if cleaned in _ALIAS_TO_SKILL:
        return _ALIAS_TO_SKILL[cleaned].normalized_key
    # Strip trailing punctuation/versions
    stripped = re.sub(r"[^a-z0-9+#.\s-]", "", cleaned).strip()
    if stripped in _ALIAS_TO_SKILL:
        return _ALIAS_TO_SKILL[stripped].normalized_key
    return re.sub(r"[^a-z0-9]+", "_", stripped).strip("_")


def canonicalize_skill_name(raw_skill: str) -> str:
    key = normalize_skill_key(raw_skill)
    if key in SKILL_BY_KEY:
        return SKILL_BY_KEY[key].canonical_name
    return (raw_skill or "").strip()


def extract_skills_from_text(text: str) -> list[str]:
    """Deterministically detect canonical technical skills present in free text."""
    if not text:
        return []
    found: dict[str, str] = {}
    lower_text = text.lower()
    for skill in CANONICAL_SKILLS:
        matched = False
        for alias in (skill.canonical_name.lower(), *skill.aliases):
            if len(alias) <= 2 and alias in _STRICT_WORD_SKILLS:
                if alias == "go":
                    if re.search(r"\b(?:Go|Golang)\b", text):
                        matched = True
                        break
                elif alias in ("ts", "js", "py", "ml"):
                    if re.search(rf"\b{re.escape(alias)}\b", lower_text):
                        # Avoid matching generic "py" in file paths unless clearly tech context
                        if alias == "py" and not re.search(r"\b(?:python|\.py\b)", lower_text):
                            continue
                        matched = True
                        break
                continue
            escaped = re.escape(alias)
            if alias in ("c++",):
                if re.search(r"(?<![A-Za-z0-9])c\+\+(?![A-Za-z0-9])", lower_text):
                    matched = True
                    break
            elif re.search(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", lower_text):
                matched = True
                break
        if matched:
            found[skill.normalized_key] = skill.canonical_name
    return sorted(found.values())


def categorize_skills(skills: list[str]) -> list[dict[str, object]]:
    groups: dict[str, list[str]] = {}
    for raw in skills:
        canonical = canonicalize_skill_name(raw)
        key = normalize_skill_key(canonical)
        category = SKILL_BY_KEY[key].category if key in SKILL_BY_KEY else "other"
        bucket = groups.setdefault(category, [])
        if canonical not in bucket:
            bucket.append(canonical)
    labels = {
        "language": "Languages",
        "frontend": "Frontend",
        "backend": "Backend & APIs",
        "database": "Databases & Storage",
        "ai_ml": "AI / ML / RAG",
        "cloud": "Cloud",
        "devops": "DevOps & CI/CD",
        "testing": "Testing & QA",
        "systems": "Systems & Messaging",
        "architecture": "Architecture",
        "security": "Security & Auth",
        "data": "Data Engineering",
        "fundamentals": "CS Fundamentals",
        "tooling": "Tooling",
        "other": "Other Skills",
    }
    return [
        {"category": labels.get(cat, cat.title()), "skills": sorted(vals)}
        for cat, vals in sorted(groups.items())
    ]


def deterministic_embed_text(text: str, dim: int = 768) -> list[float]:
    """
    Create a deterministic, L2-normalized dense vector using signed feature hashing
    over word unigrams, bigrams, canonical skills, and character trigrams.
    Used when Gemini embeddings are unavailable so semantic search works offline.
    """
    vec = [0.0] * dim
    normalized = (text or "").lower()
    tokens = re.findall(r"[a-z0-9+#.]{2,}", normalized)
    if not tokens:
        return vec

    features: list[tuple[str, float]] = []
    # Word unigrams (weight 1.5)
    for tok in tokens:
        features.append((f"w:{tok}", 1.5))
    # Bigrams (weight 1.2)
    for i in range(len(tokens) - 1):
        features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 1.2))
    # Canonical skill keys (strong weight 3.0)
    for skill in extract_skills_from_text(text):
        features.append((f"s:{normalize_skill_key(skill)}", 3.0))
    # Char trigrams for morphological tolerance (weight 0.4)
    compact = " ".join(tokens)[:600]
    for i in range(max(0, len(compact) - 2)):
        features.append((f"c:{compact[i:i + 3]}", 0.4))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(vec_a: list[float] | None, vec_b: list[float] | None) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=False))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))
