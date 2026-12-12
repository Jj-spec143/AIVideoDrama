import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

Future<Database> openPlatformOutboxDatabase({DatabaseFactory? factoryOverride}) async {
  final DatabaseFactory factory;
  if (Platform.isLinux || Platform.isWindows || Platform.isMacOS) {
    sqfliteFfiInit();
    factory = databaseFactoryFfi;
  } else {
    factory = factoryOverride ?? databaseFactory;
  }

  final directory = await getApplicationSupportDirectory();
  final databasePath = path.join(directory.path, 'ai_drama_sync.sqlite');
  return factory.openDatabase(databasePath);
}
