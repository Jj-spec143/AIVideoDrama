import 'package:sqflite_common/sqlite_api.dart';

Future<Database> openPlatformOutboxDatabase({DatabaseFactory? factoryOverride}) {
  throw UnsupportedError(
    'The SQLite outbox is not yet available on this platform.',
  );
}
