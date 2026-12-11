import 'package:sqflite/sqflite.dart';

Future<Database> openPlatformOutboxDatabase() {
  throw UnsupportedError(
    'The SQLite outbox is not yet available on this platform.',
  );
}
