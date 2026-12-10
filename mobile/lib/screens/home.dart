// Ana kabuk: alt sekmeler, üstte adım adım ilerleme çubuğu, Geri tuşu davranışı.
//
// Geri tuşu: önce açık katman (ilan detayı vb.) kapanır; başka sekmedeyken Genel Bakış'a döner;
// Genel Bakış'ta "tekrar basın" uyarısı çıkar, ancak ikinci basışta uygulamadan çıkılır.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import '../models.dart';
import '../widgets/k_logo.dart';
import '../widgets/ui.dart';
import 'cvs.dart';
import 'jobs.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api, required this.user, required this.onSignOut, required this.onReplayIntro});
  final Api api;
  final User user;
  final VoidCallback onSignOut;
  final VoidCallback onReplayIntro;

  @override
  State<HomeScreen> createState() => HomeScreenState();
}

class HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  DateTime? _lastBack;
  /// Ziyaret edilen bölümler: Geri tuşu ve üstteki ← bir önceki bölüme döner.
  final List<int> _history = [];
  static const _titles = ['Genel Bakış', 'İlanlar', 'CV’lerim', 'Hesap'];
  final viewed = <String>{};
  final jobsKey = GlobalKey<JobsScreenState>();
  final cvsKey = GlobalKey<CvsScreenState>();

  // Adım durumu (Genel Bakış ve üst çubuk paylaşır)
  bool? hasBaseCv;
  List<Job> jobs = const [];
  List<GeneratedCv> cvs = const [];
  int unread = 0;
  String? error;
  bool loading = true;

  @override
  void initState() {
    super.initState();
    refresh();
    WidgetsBinding.instance.addPostFrameCallback((_) => _firstLoginNotice());
  }

  /// Uygulamaya ilk kez giren kullanıcıya ilanların nasıl saklandığını anlatır (cihaz ve hesap başına bir kez).
  Future<void> _firstLoginNotice() async {
    final api = widget.api;
    final userId = widget.user.id;
    if (await api.noticeSeen(userId) || !mounted) return;
    await showJobsNotice(context);
    await api.markNoticeSeen(userId);
  }

  Future<void> refresh() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final results = await Future.wait([
        widget.api.hasBaseCv(),
        widget.api.jobs(),
        widget.api.generatedCvs(),
        widget.api.notifications(),
      ]);
      if (!mounted) return;
      setState(() {
        hasBaseCv = results[0] as bool;
        jobs = results[1] as List<Job>;
        cvs = results[2] as List<GeneratedCv>;
        unread = (results[3] as Notifications).unread;
      });
    } on ApiException catch (e) {
      if (e.unauthorized) {
        widget.onSignOut();
        return;
      }
      if (mounted) setState(() => error = e.message);
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  void goTo(int tab) {
    if (tab == _tab) return;
    setState(() {
      _history.remove(tab);
      _history.add(_tab);
      _tab = tab;
    });
  }

  bool get canGoBack => _history.isNotEmpty;

  void goBack() {
    if (_history.isEmpty) return;
    HapticFeedback.selectionClick();
    setState(() => _tab = _history.removeLast());
  }

  void markViewed(String id) => setState(() => viewed.add(id));

  void updateJob(Job job) {
    setState(() => jobs = [for (final j in jobs) j.id == job.id ? job : j]);
  }

  int get step {
    if (hasBaseCv != true) return 0;
    if (!jobs.any((j) => j.pick == 'picked')) return 1;
    if (cvs.isEmpty) return 2;
    return 3;
  }

  void _onBack() {
    if (_history.isNotEmpty) {
      goBack();
      return;
    }
    if (_tab != 0) {
      setState(() => _tab = 0);
      return;
    }
    final now = DateTime.now();
    if (_lastBack != null && now.difference(_lastBack!) < const Duration(milliseconds: 2500)) {
      SystemNavigator.pop();
      return;
    }
    _lastBack = now;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(const SnackBar(
        content: Text('Uygulamadan çıkmak için tekrar Geri’ye basın'),
        behavior: SnackBarBehavior.floating,
        duration: Duration(milliseconds: 2500),
      ));
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      OverviewPage(home: this),
      JobsScreen(key: jobsKey, home: this),
      CvsScreen(key: cvsKey, home: this),
      AccountPage(home: this),
    ];
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _onBack();
      },
      child: Scaffold(
        extendBody: true,
        appBar: AppBar(
          backgroundColor: Palette.pearl.withValues(alpha: 0.9),
          scrolledUnderElevation: 0,
          titleSpacing: canGoBack ? 0 : 12,
          automaticallyImplyLeading: false,
          leading: canGoBack
              ? IconButton(
                  tooltip: 'Geri: ${_titles[_history.last]}',
                  icon: const Icon(Icons.arrow_back),
                  onPressed: goBack,
                )
              : null,
          title: Row(children: [
            const Hero(tag: 'k-logo', child: KLogo(size: 34, alive: true)),
            const SizedBox(width: 8),
            Text('Kariyerizin', style: Theme.of(context).textTheme.titleLarge),
          ]),
          actions: [
            IconButton(
              tooltip: 'Bildirimler',
              onPressed: () => showNotifications(context, widget.api).then((_) => refresh()),
              icon: Badge(isLabelVisible: unread > 0, label: Text('$unread'), child: const Icon(Icons.notifications_none)),
            ),
          ],
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(62),
            child: StepBar(current: step, onTap: (i) => goTo(const [0, 1, 1, 2][i])),
          ),
        ),
        body: Stack(children: [
          const AmbientBackground(),
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 320),
            switchInCurve: Curves.easeOutCubic,
            transitionBuilder: (child, anim) => FadeTransition(
              opacity: anim,
              child: SlideTransition(
                position: Tween(begin: const Offset(0, 0.03), end: Offset.zero).animate(anim),
                child: child,
              ),
            ),
            child: KeyedSubtree(key: ValueKey(_tab), child: pages[_tab]),
          ),
        ]),
        bottomNavigationBar: NavigationBar(
          selectedIndex: _tab,
          onDestinationSelected: goTo,
          backgroundColor: Colors.white.withValues(alpha: 0.92),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Genel Bakış'),
            NavigationDestination(icon: Icon(Icons.work_outline), selectedIcon: Icon(Icons.work), label: 'İlanlar'),
            NavigationDestination(icon: Icon(Icons.description_outlined), selectedIcon: Icon(Icons.description), label: 'CV’lerim'),
            NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Hesap'),
          ],
        ),
      ),
    );
  }
}

/// Ana CV → İlan seç → İlana özel CV → Onay. Her adıma geri dönülebilir.
class StepBar extends StatelessWidget {
  const StepBar({super.key, required this.current, required this.onTap});
  final int current;
  final ValueChanged<int> onTap;
  static const labels = ['Ana CV', 'İlan seç', 'Özel CV', 'Onay'];

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      child: Column(children: [
        Row(children: [
          for (var i = 0; i < labels.length; i++)
            Expanded(
              child: InkWell(
                borderRadius: BorderRadius.circular(10),
                onTap: () {
                  HapticFeedback.selectionClick();
                  onTap(i);
                },
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Column(children: [
                    AnimatedContainer(
                      duration: const Duration(milliseconds: 300),
                      width: 24,
                      height: 24,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: i < current ? scheme.primary : (i == current ? scheme.primaryContainer : Colors.white),
                        border: Border.all(color: i <= current ? scheme.primary : Palette.slate.withValues(alpha: 0.2)),
                      ),
                      child: i < current
                          ? const Icon(Icons.check, size: 14, color: Colors.white)
                          : Text('${i + 1}', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: scheme.primary)),
                    ),
                    const SizedBox(height: 2),
                    Text(labels[i],
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: i == current ? FontWeight.w700 : FontWeight.w500,
                          color: Palette.slate.withValues(alpha: i <= current ? 0.9 : 0.5),
                        )),
                  ]),
                ),
              ),
            ),
        ]),
        const SizedBox(height: 4),
        ClipRRect(
          borderRadius: BorderRadius.circular(4),
          child: TweenAnimationBuilder<double>(
            tween: Tween(end: (current + 0.5) / labels.length),
            duration: const Duration(milliseconds: 600),
            curve: Curves.easeOutCubic,
            builder: (_, v, __) => LinearProgressIndicator(value: v, minHeight: 4),
          ),
        ),
      ]),
    );
  }
}

class OverviewPage extends StatelessWidget {
  const OverviewPage({super.key, required this.home});
  final HomeScreenState home;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final picked = home.jobs.where((j) => j.pick == 'picked').length;
    final pending = home.jobs.where((j) => j.pick.isEmpty).length;
    final top = [...home.jobs.where((j) => j.score != null)]..sort((a, b) => b.score!.compareTo(a.score!));
    final name = home.widget.user.displayName;
    final next = const [
      ('Referans Ana CV’nizi web sitesinden yükleyin.', null),
      ('İlanları inceleyip size uyanları seçin.', 1),
      ('Seçtiğiniz ilana özel CV yazdırın.', 1),
      ('Üretilen CV’leri gözden geçirin ve onaylayın.', 2),
    ][home.step];
    return RefreshIndicator(
      onRefresh: home.refresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 110),
        children: [
          RiseIn(
            child: Text('Merhaba${name.isEmpty ? '' : ', $name'}', style: theme.textTheme.headlineMedium),
          ),
          const SizedBox(height: 12),
          if (home.error != null) ...[ErrorBanner(message: home.error!, onRetry: home.refresh), const SizedBox(height: 12)],
          if (home.loading && home.jobs.isEmpty)
            const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
          else ...[
            RiseIn(
              index: 1,
              child: Card(
                child: ListTile(
                  leading: const Icon(Icons.flag_outlined),
                  title: const Text('Sıradaki adım'),
                  subtitle: Text(next.$1),
                  trailing: next.$2 == null ? null : const Icon(Icons.chevron_right),
                  onTap: next.$2 == null ? null : () => home.goTo(next.$2!),
                ),
              ),
            ),
            const SizedBox(height: 8),
            RiseIn(
              index: 2,
              child: GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                childAspectRatio: 1.9,
                mainAxisSpacing: 8,
                crossAxisSpacing: 8,
                children: [
                  _Stat(value: home.jobs.length, label: 'kayıtlı ilan', onTap: () => home.goTo(1)),
                  _Stat(value: pending, label: 'incelenmeyi bekliyor', onTap: () => home.goTo(1)),
                  _Stat(value: picked, label: 'seçtiğiniz', onTap: () => home.goTo(1)),
                  _Stat(value: home.cvs.length, label: 'üretilen CV', onTap: () => home.goTo(2)),
                ],
              ),
            ),
            const SizedBox(height: 16),
            if (top.isNotEmpty) ...[
              Text('En uygun ilanlar', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              for (final (i, job) in top.take(5).indexed)
                RiseIn(index: 3 + i, child: JobTile(job: job, home: home)),
            ],
          ],
        ],
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.value, required this.label, this.onTap});
  final int value;
  final String label;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: [
            TweenAnimationBuilder<double>(
              tween: Tween(begin: 0, end: value.toDouble()),
              duration: const Duration(milliseconds: 900),
              curve: Curves.easeOutCubic,
              builder: (_, v, __) =>
                  Text('${v.round()}', style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800)),
            ),
            Text(label, style: TextStyle(fontSize: 12.5, color: Palette.slate.withValues(alpha: 0.6))),
          ]),
        ),
      ),
    );
  }
}

class AccountPage extends StatelessWidget {
  const AccountPage({super.key, required this.home});
  final HomeScreenState home;

  @override
  Widget build(BuildContext context) {
    final user = home.widget.user;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 110),
      children: [
        RiseIn(
          child: Card(
            child: ListTile(
              leading: CircleAvatar(child: Text(user.initial)),
              title: Text(user.displayName.isEmpty ? 'Hesabım' : user.displayName),
              subtitle: Text(user.email),
            ),
          ),
        ),
        RiseIn(
          index: 1,
          child: Card(
            child: Column(children: [
              ListTile(
                leading: const Icon(Icons.auto_awesome_outlined),
                title: const Text('İzi tekrar izle'),
                subtitle: const Text('Kristal K açılışını yeniden oynatır'),
                onTap: home.widget.onReplayIntro,
              ),
              ListTile(
                leading: const Icon(Icons.info_outline),
                title: const Text('İlanlar nasıl saklanır?'),
                subtitle: const Text('Kaydetme, geçme ve günlük yenileme kuralları'),
                onTap: () => showJobsNotice(context),
              ),
              ListTile(
                leading: const Icon(Icons.dns_outlined),
                title: const Text('Sunucu adresi'),
                subtitle: Text(home.widget.api.server),
                onTap: () async {
                  if (await showServerDialog(context, home.widget.api) == true) home.widget.onSignOut();
                },
              ),
              ListTile(
                leading: const Icon(Icons.logout),
                title: const Text('Çıkış yap'),
                onTap: () async {
                  try {
                    await home.widget.api.logout();
                  } on ApiException {
                    // oturum yerelde zaten silindi
                  }
                  home.widget.onSignOut();
                },
              ),
            ]),
          ),
        ),
        const SizedBox(height: 8),
        Text(
          'Referans Ana CV, otomasyon, IMAP gelen kutusu ve yönetim ayarları web sitesindedir. '
          'Mobil uygulama ilanları incelemek, seçmek ve ilana özel CV yazdırmak içindir. '
          'Hiçbir başvuru sizin onayınız olmadan gönderilmez.',
          style: TextStyle(fontSize: 12.5, color: Palette.slate.withValues(alpha: 0.6)),
        ),
      ],
    );
  }
}

Future<void> showNotifications(BuildContext context, Api api) async {
  await showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (context) => FutureBuilder<Notifications>(
      future: api.notifications(),
      builder: (context, snap) {
        if (snap.hasError) return Padding(padding: const EdgeInsets.all(20), child: ErrorBanner(message: '${snap.error}'));
        if (!snap.hasData) return const SizedBox(height: 200, child: Center(child: CircularProgressIndicator()));
        final items = snap.data!.items;
        if (snap.data!.unread > 0) api.markNotificationsRead().ignore();
        return ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.7),
          child: items.isEmpty
              ? const Padding(padding: EdgeInsets.all(32), child: Text('Bildirim yok.', textAlign: TextAlign.center))
              : ListView(shrinkWrap: true, children: [
                  for (final n in items)
                    ListTile(
                      leading: Icon(
                        n.level == 'error' ? Icons.error_outline : (n.level == 'warning' ? Icons.warning_amber : Icons.info_outline),
                        color: n.level == 'error' ? Colors.red : (n.level == 'warning' ? Colors.orange : Palette.aqua),
                      ),
                      title: Text(n.title, style: TextStyle(fontWeight: n.read ? FontWeight.w400 : FontWeight.w700)),
                      subtitle: Text(n.message, maxLines: 3, overflow: TextOverflow.ellipsis),
                    ),
                ]),
        );
      },
    ),
  );
}


/// İlanların saklanma kuralları: ilk girişte ve Hesap sayfasından yeniden açılabilir.
Future<void> showJobsNotice(BuildContext context) {
  Widget line(IconData icon, Color color, String text) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, size: 22, color: color),
          const SizedBox(width: 12),
          Expanded(child: Text(text, style: const TextStyle(height: 1.35))),
        ]),
      );
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (context) => AlertDialog(
      icon: const Icon(Icons.info_outline, color: Palette.aqua, size: 32),
      title: const Text('İlanlar nasıl saklanır?'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          line(Icons.autorenew, Palette.aqua, 'İlanlar her gün yenilenir.'),
          line(Icons.bookmark_add_outlined, const Color(0xFF2E9E6E),
              'Beğendiğiniz ilanları “Seç” ile kaydedin; kaydettikleriniz Seçtiklerim’de kalır.'),
          line(Icons.undo, Palette.lavender, '“Geç” dediğiniz ilanları aynı gün içinde yeniden görebilirsiniz.'),
          line(Icons.delete_outline, const Color(0xFFC8664E),
              'Kaydetmediğiniz ilanlar gün sonunda silinir; göz atıp kaydetmediğiniz ilanlara sonradan erişemezsiniz.'),
          const SizedBox(height: 4),
          const Text('Beğendiğiniz ilanları kaydetmeyi unutmayın :)',
              textAlign: TextAlign.center, style: TextStyle(fontWeight: FontWeight.w700)),
        ]),
      ),
      actions: [FilledButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Anladım'))],
    ),
  );
}
