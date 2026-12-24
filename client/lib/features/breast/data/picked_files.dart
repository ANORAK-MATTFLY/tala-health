import 'dart:io';

import 'package:file_selector/file_selector.dart';

import 'tala_api.dart';

/// Reads what the user picked or dropped. A folder stands for the images inside it, because exams are often exported
/// as one folder. Anything that cannot be read gives a message, never silence.
///
/// [maxBytes] is for all of them together.
Future<List<UploadFile>> readPickedFiles(List<XFile> picked, {int max = TalaApi.maxImages, int? maxBytes}) async {
  final files = <XFile>[];
  for (final item in picked) {
    if (!FileSystemEntity.isDirectorySync(item.path)) {
      files.add(item);
      continue;
    }
    final name = _baseName(item.path);
    final List<XFile> inside;
    try {
      inside = [
        await for (final e in Directory(item.path).list(recursive: true, followLinks: false))
          if (e is File && !_baseName(e.path).startsWith('.')) XFile(e.path),
      ]..sort((a, b) => a.path.compareTo(b.path));
    } on FileSystemException {
      throw TalaApiException('Impossible de lire le dossier « $name ».');
    }
    if (inside.isEmpty) throw TalaApiException('Le dossier « $name » est vide.');
    files.addAll(inside);
  }
  // Checked before reading: a folder can hold gigabytes.
  if (files.length > max) {
    throw TalaApiException('${files.length} fichiers reçus. Importez au plus $max images à la fois.');
  }
  if (maxBytes != null) {
    var bytes = 0;
    for (final f in files) {
      bytes += await f.length().onError<FileSystemException>((_, _) => 0); // said below, when it is read
    }
    if (bytes > maxBytes) {
      throw TalaApiException('Ces fichiers sont trop volumineux : ${maxBytes ~/ (1024 * 1024)} Mo au plus. '
          'Choisissez le dossier d\'une seule série.');
    }
  }
  return [
    for (final f in files)
      UploadFile(
        _baseName(f.path),
        await f.readAsBytes().onError<FileSystemException>(
            (_, _) => throw TalaApiException('Impossible de lire le fichier « ${_baseName(f.path)} ».')),
      ),
  ];
}

String _baseName(String path) => path.split(Platform.isWindows ? RegExp(r'[\\/]') : '/').lastWhere((p) => p.isNotEmpty);
