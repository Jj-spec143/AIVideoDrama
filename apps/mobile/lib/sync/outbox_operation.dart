import 'dart:convert';

class OutboxOperation {
  const OutboxOperation({
    required this.operationId,
    required this.ownerId,
    required this.projectId,
    required this.baseVersion,
    required this.changes,
    required this.createdAt,
    this.attempts = 0,
    this.lastError,
  });

  final String operationId;
  final String ownerId;
  final String projectId;
  final int baseVersion;
  final Map<String, Object?> changes;
  final DateTime createdAt;
  final int attempts;
  final String? lastError;

  String get encodedChanges => jsonEncode(changes);

  Map<String, Object?> toRow() => {
        'operation_id': operationId,
        'owner_id': ownerId,
        'project_id': projectId,
        'base_version': baseVersion,
        'changes_json': encodedChanges,
        'created_at': createdAt.toUtc().millisecondsSinceEpoch,
        'attempts': attempts,
        'last_error': lastError,
      };

  factory OutboxOperation.fromRow(Map<String, Object?> row) {
    return OutboxOperation(
      operationId: row['operation_id']! as String,
      ownerId: row['owner_id']! as String,
      projectId: row['project_id']! as String,
      baseVersion: row['base_version']! as int,
      changes: (jsonDecode(row['changes_json']! as String) as Map)
          .cast<String, Object?>(),
      createdAt: DateTime.fromMillisecondsSinceEpoch(
        row['created_at']! as int,
        isUtc: true,
      ),
      attempts: row['attempts']! as int,
      lastError: row['last_error'] as String?,
    );
  }

  OutboxOperation copyWith({int? attempts, String? lastError}) {
    return OutboxOperation(
      operationId: operationId,
      ownerId: ownerId,
      projectId: projectId,
      baseVersion: baseVersion,
      changes: changes,
      createdAt: createdAt,
      attempts: attempts ?? this.attempts,
      lastError: lastError,
    );
  }
}
