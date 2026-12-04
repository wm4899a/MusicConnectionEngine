-- Initial curated genre relationships
-- Run after 002_genre_relationships.sql

INSERT INTO genre_relationships (
    source_genre_id,
    target_genre_id,
    relationship_type,
    source_name,
    source_url
)
SELECT
    child.genre_id,
    parent.genre_id,
    'subgenre_of',
    'Encyclopaedia Britannica',
    'https://www.britannica.com/art/hard-bop'
FROM genres AS child
CROSS JOIN genres AS parent
WHERE child.name = 'hard bop'
  AND parent.name = 'jazz'
ON CONFLICT (
    source_genre_id,
    target_genre_id,
    relationship_type
) DO NOTHING;