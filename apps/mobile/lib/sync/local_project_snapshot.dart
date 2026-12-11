class LocalProjectSnapshot {
  const LocalProjectSnapshot({
    required this.ownerId,
    required this.projectId,
    required this.title,
    required this.serverVersion,
    required this.updatedAt,
    this.premise,
    this.genre,
    this.status = 'draft',
  });

  final String ownerId;
  final String projectId;
  final String title;
  final String? premise;
  final String? genre;
  final String status;
  final int serverVersion;
  final DateTime updatedAt;

  Map<String, Object?> toRow() => {
        'owner_id': ownerId,
        'project_id': projectId,
        'title': title,
        'premise': premise,
        'genre': genre,
        'status': status,
        'server_version': serverVersion,
        'updated_at': updatedAt.toUtc().millisecondsSinceEpoch,
      };

  factory LocalProjectSnapshot.fromRow(Map<String, Object?> row) {
    return LocalProjectSnapshot(
      ownerId: row['owner_id']! as String,
      projectId: row['project_id']! as String,
      title: row['title']! as String,
      premise: row['premise'] as String?,
      genre: row['genre'] as String?,
      status: row['status'] as String? ?? 'draft',
      serverVersion: row['server_version']! as int,
      updatedAt: DateTime.fromMillisecondsSinceEpoch(
        row['updated_at']! as int,
        isUtc: true,
      ),
    );
  }
}
