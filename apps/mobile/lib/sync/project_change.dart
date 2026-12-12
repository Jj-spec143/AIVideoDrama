class ProjectChange {
  const ProjectChange({
    required this.cursor,
    required this.projectId,
    required this.eventType,
    required this.baseVersion,
    required this.projectVersion,
    required this.changes,
    required this.createdAt,
  });

  final int cursor;
  final String projectId;
  final String eventType;
  final int baseVersion;
  final int projectVersion;
  final Map<String, Object?> changes;
  final DateTime createdAt;

  factory ProjectChange.fromJson(Map<String, dynamic> json) {
    final rawChanges = json['changes'];
    if (rawChanges is! Map) {
      throw const FormatException('Project change payload must be an object.');
    }
    final createdAtValue = json['created_at'];
    if (createdAtValue is! String) {
      throw const FormatException('Project change timestamp must be a string.');
    }
    final createdAt = DateTime.tryParse(createdAtValue);
    if (createdAt == null) {
      throw const FormatException('Project change timestamp is invalid.');
    }
    final cursor = json['cursor'];
    final projectId = json['project_id'];
    final eventType = json['event_type'];
    final baseVersion = json['base_version'];
    final projectVersion = json['project_version'];
    if (cursor is! int ||
        projectId is! String ||
        eventType is! String ||
        baseVersion is! int ||
        projectVersion is! int) {
      throw const FormatException('Project change is missing required fields.');
    }
    return ProjectChange(
      cursor: cursor,
      projectId: projectId,
      eventType: eventType,
      baseVersion: baseVersion,
      projectVersion: projectVersion,
      changes: rawChanges.cast<String, Object?>(),
      createdAt: createdAt.toUtc(),
    );
  }
}

class ProjectChangesPage {
  const ProjectChangesPage({
    required this.changes,
    required this.nextCursor,
  });

  final List<ProjectChange> changes;
  final int nextCursor;

  factory ProjectChangesPage.fromJson(Map<String, dynamic> json) {
    final rawChanges = json['changes'];
    final nextCursor = json['next_cursor'];
    if (rawChanges is! List || nextCursor is! int || nextCursor < 0) {
      throw const FormatException('Project change page is invalid.');
    }
    return ProjectChangesPage(
      changes: rawChanges.map((item) {
        if (item is! Map<String, dynamic>) {
          throw const FormatException('Project change must be an object.');
        }
        return ProjectChange.fromJson(item);
      }).toList(growable: false),
      nextCursor: nextCursor,
    );
  }
}
