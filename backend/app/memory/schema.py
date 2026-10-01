import sqlite3


def initialize_memory_schema(
    connection: sqlite3.Connection,
) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS memories (
            memory_id TEXT PRIMARY KEY,
            memory_type TEXT NOT NULL
                CHECK (
                    memory_type IN (
                        'semantic',
                        'episodic',
                        'procedural'
                    )
                ),
            scope_type TEXT NOT NULL
                CHECK (
                    scope_type IN (
                        'global',
                        'personal',
                        'project'
                    )
                ),
            project_id TEXT,
            topic TEXT
                CHECK (
                    topic IS NULL
                    OR length(trim(topic))
                        BETWEEN 1 AND 120
                ),
            source_type TEXT NOT NULL
                CHECK (
                    length(trim(source_type))
                    BETWEEN 1 AND 40
                ),
            source_reference TEXT
                CHECK (
                    source_reference IS NULL
                    OR length(source_reference) <= 500
                ),
            confidence REAL NOT NULL
                CHECK (
                    confidence >= 0.0
                    AND confidence <= 1.0
                ),
            sensitivity TEXT NOT NULL
                CHECK (
                    sensitivity IN (
                        'standard',
                        'sensitive'
                    )
                ),
            confirmation_status TEXT NOT NULL
                CHECK (
                    confirmation_status IN (
                        'not_required',
                        'confirmed'
                    )
                ),
            expires_at TEXT,
            is_active INTEGER NOT NULL DEFAULT 1
                CHECK (is_active IN (0, 1)),
            deactivated_at TEXT,
            current_version INTEGER NOT NULL DEFAULT 1
                CHECK (current_version >= 1),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id)
                REFERENCES projects(project_id)
                ON DELETE RESTRICT,
            CHECK (
                (
                    scope_type = 'project'
                    AND project_id IS NOT NULL
                )
                OR (
                    scope_type IN (
                        'global',
                        'personal'
                    )
                    AND project_id IS NULL
                )
            ),
            CHECK (
                (
                    is_active = 1
                    AND deactivated_at IS NULL
                )
                OR (
                    is_active = 0
                    AND deactivated_at IS NOT NULL
                )
            )
        );

        CREATE INDEX IF NOT EXISTS
            idx_memories_active_scope_updated
        ON memories (
            is_active,
            scope_type,
            project_id,
            updated_at DESC,
            memory_id ASC
        );

        CREATE INDEX IF NOT EXISTS
            idx_memories_active_type_updated
        ON memories (
            is_active,
            memory_type,
            updated_at DESC,
            memory_id ASC
        );

        CREATE TABLE IF NOT EXISTS memory_versions (
            memory_id TEXT NOT NULL,
            version_number INTEGER NOT NULL
                CHECK (version_number >= 1),
            summary TEXT NOT NULL
                CHECK (
                    length(trim(summary))
                    BETWEEN 1 AND 500
                ),
            content TEXT NOT NULL
                CHECK (
                    length(trim(content))
                    BETWEEN 1 AND 8000
                ),
            change_kind TEXT NOT NULL
                CHECK (
                    change_kind IN (
                        'created',
                        'corrected',
                        'consolidated'
                    )
                ),
            change_reason TEXT
                CHECK (
                    change_reason IS NULL
                    OR length(change_reason) <= 500
                ),
            created_by TEXT NOT NULL
                CHECK (
                    created_by IN (
                        'user',
                        'nara',
                        'system'
                    )
                ),
            created_at TEXT NOT NULL,
            PRIMARY KEY (
                memory_id,
                version_number
            ),
            FOREIGN KEY (memory_id)
                REFERENCES memories(memory_id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS
            idx_memory_versions_memory_created
        ON memory_versions (
            memory_id,
            created_at DESC,
            version_number DESC
        );

        CREATE TABLE IF NOT EXISTS memory_relations (
            source_memory_id TEXT NOT NULL,
            target_memory_id TEXT NOT NULL,
            relation_type TEXT NOT NULL
                CHECK (
                    relation_type IN (
                        'related_to',
                        'supports',
                        'contradicts',
                        'derived_from',
                        'supersedes'
                    )
                ),
            created_by TEXT NOT NULL
                CHECK (
                    created_by IN (
                        'user',
                        'nara',
                        'system'
                    )
                ),
            created_at TEXT NOT NULL,
            PRIMARY KEY (
                source_memory_id,
                target_memory_id,
                relation_type
            ),
            FOREIGN KEY (source_memory_id)
                REFERENCES memories(memory_id)
                ON DELETE CASCADE,
            FOREIGN KEY (target_memory_id)
                REFERENCES memories(memory_id)
                ON DELETE CASCADE,
            CHECK (
                source_memory_id
                <> target_memory_id
            )
        );

        CREATE INDEX IF NOT EXISTS
            idx_memory_relations_target
        ON memory_relations (
            target_memory_id,
            relation_type,
            source_memory_id
        );

        CREATE TABLE IF NOT EXISTS memory_lifecycle_events (
            event_id TEXT PRIMARY KEY,
            memory_id TEXT NOT NULL,
            event_type TEXT NOT NULL
                CHECK (
                    event_type IN (
                        'deactivated',
                        'restored'
                    )
                ),
            reason TEXT NOT NULL
                CHECK (
                    length(reason) BETWEEN 1 AND 500
                ),
            created_by TEXT NOT NULL
                CHECK (
                    created_by IN (
                        'user',
                        'nara',
                        'system'
                    )
                ),
            created_at TEXT NOT NULL,
            FOREIGN KEY (memory_id)
                REFERENCES memories(memory_id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS
            idx_memory_lifecycle_memory_created
            ON memory_lifecycle_events(
                memory_id,
                created_at DESC
            );

        CREATE TABLE IF NOT EXISTS memory_embeddings (
            memory_id TEXT NOT NULL,
            version_number INTEGER NOT NULL
                CHECK (version_number >= 1),
            provider TEXT NOT NULL
                CHECK (
                    length(trim(provider))
                    BETWEEN 1 AND 40
                ),
            model TEXT NOT NULL
                CHECK (
                    length(trim(model))
                    BETWEEN 1 AND 120
                ),
            dimensions INTEGER NOT NULL
                CHECK (
                    dimensions BETWEEN 1 AND 8192
                ),
            vector_json TEXT NOT NULL
                CHECK (length(vector_json) >= 3),
            content_hash TEXT NOT NULL
                CHECK (length(content_hash) = 64),
            created_at TEXT NOT NULL,
            PRIMARY KEY (
                memory_id,
                version_number,
                provider,
                model
            ),
            FOREIGN KEY (
                memory_id,
                version_number
            )
                REFERENCES memory_versions(
                    memory_id,
                    version_number
                )
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS
            idx_memory_embeddings_provider_model
            ON memory_embeddings(
                provider,
                model,
                memory_id,
                version_number
            );

        """
    )