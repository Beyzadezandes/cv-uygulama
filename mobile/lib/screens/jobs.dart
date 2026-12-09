// İlanlar: filtre, arama, ilan detayı katmanı (arka plan kararır), seç / geç.
// Açılmış ilanlar listede soluk görünür.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../models.dart';
import '../widgets/k_logo.dart';
import '../widgets/ui.dart';
import 'cvs.dart';
import 'home.dart';

class JobsScreen extends StatefulWidget {
  const JobsScreen({super.key, required this.home});
  final HomeScreenState home;

  @override
  State<JobsScreen> createState() => JobsScreenState();
}

class JobsScreenState extends State<JobsScreen> {
  String _filter = 'pending';
  String _query = '';

  static const filters = [('pending', 'Bekleyen'), ('picked', 'Seçtiklerim'), ('passed', 'Geçtiklerim'), ('all', 'Tümü')];

  @override
  Widget build(BuildContext context) {
    final home = widget.home;
    final q = _query.toLowerCase();
    final list = home.jobs.where((j) {
      final byFilter = switch (_filter) {
        'pending' => j.pick.isEmpty,
        'picked' => j.pick == 'picked',
        'passed' => j.pick == 'passed',
        _ => true,
      };
      return byFilter && (q.isEmpty || '${j.title} ${j.company} ${j.location}'.toLowerCase().contains(q));
    }).toList()
      ..sort((a, b) => (b.score ?? -1).compareTo(a.score ?? -1));

    return RefreshIndicator(
      onRefresh: home.refresh,
      child: CustomScrollView(slivers: [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          sliver: SliverList.list(children: [
            TextField(
              decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Başlık, şirket, şehir ara'),
              onChanged: (v) => setState(() => _query = v.trim()),
            ),
            const SizedBox(height: 8),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(children: [
                for (final (id, label) in filters)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(label),
                      selected: _filter == id,
                      onSelected: (_) => setState(() => _filter = id),
                    ),
                  ),
              ]),
            ),
            if (home.error != null) Padding(padding: const EdgeInsets.only(top: 8), child: ErrorBanner(message: home.error!, onRetry: home.refresh)),
          ]),
        ),
        if (home.loading && home.jobs.isEmpty)
          const SliverFillRemaining(child: Center(child: CircularProgressIndicator()))
        else if (list.isEmpty)
          SliverFillRemaining(
            hasScrollBody: false,
            child: Center(
              child: Padding(
                padding: const EdgeInsets.all(32),
                child: Text(
                  home.jobs.isEmpty
                      ? 'Henüz ilan yok. İlanları web sitesindeki "İlan bul" ekranından toplayın.'
                      : 'Bu filtrede ilan yok.',
                  textAlign: TextAlign.center,
                ),
              ),
            ),
          )
        else
          SliverPadding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 110),
            sliver: SliverList.builder(
              itemCount: list.length,
              itemBuilder: (_, i) => RiseIn(index: i, child: JobTile(job: list[i], home: home)),
            ),
          ),
      ]),
    );
  }
}

Color scoreColor(int? score) {
  if (score == null) return Palette.slate.withValues(alpha: 0.35);
  if (score >= 75) return const Color(0xFF2E9E6E);
  if (score >= 50) return const Color(0xFFD49A2A);
  return const Color(0xFFC8664E);
}

class JobTile extends StatelessWidget {
  const JobTile({super.key, required this.job, required this.home});
  final Job job;
  final HomeScreenState home;

  @override
  Widget build(BuildContext context) {
    final seen = home.viewed.contains(job.id);
    return AnimatedOpacity(
      duration: const Duration(milliseconds: 300),
      opacity: seen ? 0.55 : 1,
      child: Card(
        margin: const EdgeInsets.only(bottom: 8),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => openJob(context, home, job),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(children: [
              _ScoreRing(score: job.score),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(job.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  Text(
                    [job.company, job.location].where((s) => s.isNotEmpty).join(' · '),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 13, color: Palette.slate.withValues(alpha: 0.65)),
                  ),
                ]),
              ),
              if (job.pick == 'picked') const Icon(Icons.bookmark, color: Palette.aqua),
              if (job.pick == 'passed') Icon(Icons.do_not_disturb_on_outlined, color: Palette.slate.withValues(alpha: 0.4)),
            ]),
          ),
        ),
      ),
    );
  }
}

class _ScoreRing extends StatelessWidget {
  const _ScoreRing({required this.score});
  final int? score;

  @override
  Widget build(BuildContext context) {
    final color = scoreColor(score);
    return SizedBox.square(
      dimension: 44,
      child: Stack(alignment: Alignment.center, children: [
        TweenAnimationBuilder<double>(
          tween: Tween(begin: 0, end: (score ?? 0) / 100),
          duration: const Duration(milliseconds: 800),
          curve: Curves.easeOutCubic,
          builder: (_, v, __) => CircularProgressIndicator(
            value: v,
            strokeWidth: 4,
            color: color,
            backgroundColor: color.withValues(alpha: 0.15),
          ),
        ),
        Text(score == null ? '–' : '$score', style: TextStyle(fontWeight: FontWeight.w800, color: color)),
      ]),
    );
  }
}

/// İlan detayı katmanı: arka plan kararıp bulanıklaşır, Geri tuşu ya da aşağı kaydırma kapatır.
Future<void> openJob(BuildContext context, HomeScreenState home, Job job) async {
  home.markViewed(job.id);
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    barrierColor: Palette.slate.withValues(alpha: 0.45),
    builder: (_) => _JobSheet(home: home, jobId: job.id),
  );
}

class _JobSheet extends StatefulWidget {
  const _JobSheet({required this.home, required this.jobId});
  final HomeScreenState home;
  final String jobId;

  @override
  State<_JobSheet> createState() => _JobSheetState();
}

class _JobSheetState extends State<_JobSheet> {
  bool _busy = false;
  String? _error;

  Job get job => widget.home.jobs.firstWhere((j) => j.id == widget.jobId);

  Future<void> _pick(String decision) async {
    final next = job.pick == decision ? '' : decision;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = await widget.home.widget.api.pick(job.id, next);
      HapticFeedback.mediumImpact();
      widget.home.updateJob(job.copyWith(pick: updated.pick));
      if (mounted) setState(() {});
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final j = job;
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.85,
      minChildSize: 0.4,
      maxChildSize: 0.95,
      builder: (context, scroll) => ListView(
        controller: scroll,
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
        children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            _ScoreRing(score: j.score),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(j.title, style: theme.textTheme.titleLarge),
                Text([j.company, j.location, j.source].where((s) => s.isNotEmpty).join(' · '),
                    style: TextStyle(color: Palette.slate.withValues(alpha: 0.65))),
              ]),
            ),
          ]),
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: FilledButton.tonalIcon(
                onPressed: _busy ? null : () => _pick('picked'),
                icon: Icon(j.pick == 'picked' ? Icons.bookmark : Icons.bookmark_border),
                label: Text(j.pick == 'picked' ? 'Seçildi' : 'Seç'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _busy ? null : () => _pick('passed'),
                icon: const Icon(Icons.do_not_disturb_on_outlined),
                label: Text(j.pick == 'passed' ? 'Geçildi' : 'Geç'),
              ),
            ),
          ]),
          const SizedBox(height: 8),
          FilledButton.icon(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(
              builder: (_) => TailorScreen(api: widget.home.widget.api, job: j, onSaved: widget.home.refresh),
            )),
            icon: const Icon(Icons.auto_awesome),
            label: const Text('İlana özel CV yaz'),
          ),
          if (j.applyUrl.startsWith('https://') || j.applyUrl.startsWith('http://'))
            TextButton.icon(
              onPressed: () => launchUrl(Uri.parse(j.applyUrl), mode: LaunchMode.externalApplication),
              icon: const Icon(Icons.open_in_new, size: 18),
              label: const Text('İlan sayfasını aç'),
            ),
          if (_error != null) ...[const SizedBox(height: 8), ErrorBanner(message: _error!)],
          if (j.fitSummary.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('Değerlendirme', style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            Text(j.fitSummary),
          ],
          if (j.matched.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('Eşleşen yetkinlikler', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            Wrap(spacing: 6, runSpacing: 6, children: [
              for (final s in j.matched) Chip(label: Text(s), backgroundColor: Palette.ice, visualDensity: VisualDensity.compact),
            ]),
          ],
          if (j.gaps.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('Eksik görünenler', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            Wrap(spacing: 6, runSpacing: 6, children: [
              for (final s in j.gaps)
                Chip(label: Text(s), backgroundColor: const Color(0xFFFBEDE7), visualDensity: VisualDensity.compact),
            ]),
          ],
          if (j.description.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('İlan metni', style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            SelectableText(j.description, style: const TextStyle(height: 1.45)),
          ],
        ],
      ),
    );
  }
}
