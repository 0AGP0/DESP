/** DESP web — hub API → sade-ray view-model. K9 salt okuma. */
(function () {
  /* Facet + life-axis etiketleri (spectrum.key / ham traits fallback). */
  const TRAIT_API = {
    anxiety: "kaygı",
    anger: "öfke",
    depression: "karamsarlık",
    self_consciousness: "sıkılganlık",
    immoderation: "ölçüsüzlük",
    vulnerability: "kırılganlık",
    friendliness: "sıcakkanlılık",
    gregariousness: "sosyallik",
    assertiveness: "girişkenlik",
    activity_level: "hareketlilik",
    excitement_seeking: "heyecan",
    cheerfulness: "neşelilik",
    imagination: "hayal",
    artistic_interests: "sanat",
    emotionality: "duygusallık",
    adventurousness: "macera",
    intellect: "merak",
    liberalism: "değer açıklığı",
    trust: "güven",
    morality: "dürüstlük",
    altruism: "yardım",
    cooperation: "uzlaşma",
    modesty: "alçakgönüllülük",
    sympathy: "şefkat",
    self_efficacy: "öz yeterlik",
    orderliness: "düzen",
    dutifulness: "görev",
    achievement_striving: "başarı",
    self_discipline: "öz disiplin",
    cautiousness: "tedbir",
    chronotype: "uyku saati",
    sociability: "sosyallik",
    impulsivity: "dürtüsellik",
    risk_tolerance: "risk",
    spending_drive: "harcama",
    work_drive: "çalışma isteği",
    resilience: "dayanıklılık",
  };

  const STAGE_TR = {
    cold: "soğuk",
    stranger: "yabancı",
    acquaintance: "tanıdık",
    friend: "arkadaş",
    close: "yakın",
    sırdaş: "sırdaş",
  };

  const DEP_TR = {
    none: "yok",
    yok: "yok",
    mild: "hafif",
    hafif: "hafif",
    moderate: "orta",
    orta: "orta",
    severe: "ağır",
    ağır: "ağır",
    agır: "ağır",
  };

  const ROOM_TR = {
    Bedroom: "Yatak",
    Living: "Salon",
    Bath: "Banyo",
    Hall: "Hol",
    Yatak: "Yatak",
    Salon: "Salon",
    Banyo: "Banyo",
    Hol: "Hol",
    Mutfak: "Mutfak",
    /* Sipariş teslim noktası / katalog mekânları */
    HolDis: "Kapı önü",
    HolSalon: "Hol",
    HolYatak: "Hol",
    HolBanyo: "Hol",
  };

  /* Arketip (cast_v1 / personality.derive_label) → Türkçe */
  const ARCHETYPE_TR = {
    socialite: "Sosyal",
    desk_bee: "Çalışkan",
    night_owl: "Gece kuşu",
    risk_taker: "Risk sever",
    planner: "Planlı",
    balanced: "Dengeli",
  };

  /* Yaşam evresi (age_model.STAGE_BANDS + İngilizce takma adlar) */
  const LIFE_STAGE_TR = {
    "genç_yetişkin": "Genç yetişkin",
    genc_yetiskin: "Genç yetişkin",
    young_adult: "Genç yetişkin",
    "yetişkin": "Yetişkin",
    yetiskin: "Yetişkin",
    adult: "Yetişkin",
    "orta_yaş": "Orta yaş",
    orta_yas: "Orta yaş",
    middle_age: "Orta yaş",
    middle_aged: "Orta yaş",
    "yaşlı": "Yaşlı",
    yasli: "Yaşlı",
    elder: "Yaşlı",
    senior: "Yaşlı",
    retired: "Emekli",
  };

  /* Ajanda intent → şimdi ne yapıyor (hero başlığı) */
  const INTENT_TR = {
    uyanma: "Uyanıyor",
    wake: "Uyanıyor",
    wake_up: "Uyanıyor",
    work: "Çalışıyor",
    work_desk: "Masa başında çalışıyor",
    light_work: "Hafif işlerle uğraşıyor",
    meal: "Yemek yiyor",
    kahvalti: "Kahvaltı ediyor",
    breakfast: "Kahvaltı ediyor",
    oglen_yemegi: "Öğle yemeği yiyor",
    lunch: "Öğle yemeği yiyor",
    aksam_yemegi: "Akşam yemeği yiyor",
    dinner: "Akşam yemeği yiyor",
    banyo: "Banyoda",
    bakim: "Kişisel bakım yapıyor",
    dus: "Duş alıyor",
    slow_start: "Güne yavaş başlıyor",
    break: "Mola veriyor",
    leisure: "Boş zamanını değerlendiriyor",
    fun: "Eğleniyor",
    wind_down: "Günü yavaşlatıyor",
    sleep: "Uyuyor",
    nap: "Şekerleme yapıyor",
    sekerleme: "Şekerleme yapıyor",
    surf: "İnternette geziniyor",
    night_surf: "Gece internette geziniyor",
    social: "Sosyalleşiyor",
    sosyal: "Sosyalleşiyor",
    social_am: "Sabah sosyalleşiyor",
    social_pm: "Öğleden sonra sosyalleşiyor",
    social_eve: "Akşam sosyalleşiyor",
    hangout: "Takılıyor",
    chat: "Yazışıyor",
    study: "Ders çalışıyor",
    exercise: "Egzersiz yapıyor",
    shower: "Duş alıyor",
    rest: "Dinleniyor",
    dinlen: "Dinleniyor",
    idle: "Boşta",
    out: "Dışarıda",
    hobi: "Hobisiyle uğraşıyor",
    hobby: "Hobisiyle uğraşıyor",
    temizlik: "Toparlanıyor",
  };

  const PLACE_TR = {};

  /* Katalog atomları → kısa eylem (intent bilinmiyorsa yedek) */
  const ATOM_TR = {
    uyu: "uyuyor",
    kestir: "kestiriyor",
    dinlen: "dinleniyor",
    dizi: "dizi izliyor",
    muzik: "müzik dinliyor",
    tel_chat: "telefonda yazışıyor",
    scroll: "telefonda geziniyor",
    kitap: "kitap okuyor",
    yatakta_oku: "yatakta kitap okuyor",
    yatakta_tel: "yatakta telefonla yazışıyor",
    yatakta_muzik: "yatakta müzik dinliyor",
    giyin: "giyiniyor",
    pc_surf: "bilgisayarda geziniyor",
    pc_is: "bilgisayarda çalışıyor",
    mail: "e-postalara bakıyor",
    ders: "ders çalışıyor",
    ye_masa: "masada yemek yiyor",
    atistir: "bir şeyler atıştırıyor",
    yika: "yüzünü yıkıyor",
    dus: "duş alıyor",
    tuvalet: "tuvalete gidiyor",
    pencere: "pencereden bakıyor",
    cam: "camdan dışarı bakıyor",
    egzersiz: "egzersiz yapıyor",
    dans: "dans ediyor",
    yoga: "yoga yapıyor",
    enstruman: "enstrüman çalıyor",
    sehpa: "sehpayı toparlıyor",
    kahve: "kahve içiyor",
    dolap: "dolabı düzenliyor",
    komodin: "komodine bakıyor",
    lamba: "lambayla ilgileniyor",
    cizim: "çizim yapıyor",
    hikaye_yaz: "hikaye yazıyor",
    turnuva: "mobil turnuvada oynuyor",
    bilmece: "bilmeceleşiyor",
    urun_incele: "ürün inceliyor",
    masa_topla: "masayı topluyor",
    goz_molasi: "göz molası veriyor",
    sehpa_sil: "sehpayı siliyor",
    yatak_topla: "yatağı topluyor",
    gardrop_ayikla: "dolabı ayıklıyor",
    sudoku: "sudoku çözüyor",
    gunluk: "günlük tutuyor",
    foto_arsiv: "fotoğraflarını düzenliyor",
    ortak_oyku: "ortak öykü yazıyor",
    nefes: "nefes egzersizi yapıyor",
    dis_fircala: "diş fırçalıyor",
    cilt_bakim: "cilt bakımı yapıyor",
    tirnak_kes: "tırnak kesiyor",
    lavabo_temizle: "lavaboyu siliyor",
    disari: "dışarıda",
    salona: "salona geçiyor",
    banyoya: "banyoya geçiyor",
    yataga: "yatağa gidiyor",
    hol_s: "holde yürüyor",
    hol_y: "holde yürüyor",
    hol_b: "holde yürüyor",
    teslimat: "teslimatı alıyor",
  };

  /* Thought id → Türkçe (sunucu etiketi yoksa / makine adıysa yedek) */
  const THOUGHT_TR = {
    promotion: "Terfi etti",
    fired: "İşinden çıkarıldı",
    debt_cleared: "Borcunu kapattı",
    birthday: "Yaş günü",
    sleep_collapse: "Bayıldı; zorunlu dinlenme",
    sleep_debt: "Uykusuz, dikkati dağınık",
    social_good: "Sohbet etti",
    social_isolated: "Günlerdir kimseyle konuşmadı",
    surf_enjoy: "İnternette keyifli vakit geçirdi",
    cheap_food: "Ucuz yemekle idare etti",
    no_food_money: "Yemek alacak parası kalmadı",
    rent_paid: "Kirayı ödedi",
    rent_overdue: "Kira ödenemedi",
    deep_debt: "Ağır borç baskısı",
    invest_loss: "Yatırımdan zarar etti",
    invest_gain: "Yatırımdan kazandı",
    luxury_spend: "Lüks harcama yaptı",
    gamble_win: "Kumarda kazandı",
    gamble_loss: "Kumarda kaybetti",
    goal_bought: "Biriktirip hedefini aldı",
    pet_adopted: "Evcil hayvan sahiplendi",
    pet_died: "Evcil hayvanı öldü",
    pet_grief: "Evcil hayvanının yasını tutuyor",
    pet_vet: "Evcil hayvanını veterinere götürdü",
    pet_vet_skip: "Veteriner ertelendi",
    pet_joy: "Evcil hayvanıyla ilgilendi",
    pet_neglect: "Evcil hayvanı bakımsız kaldı",
    item_used: "Yeni eşyasını kullanmaya başladı",
    distress_sale: "Sıkışıp eşya sattı",
    body_neglect: "Kendini ihmal ediyor, halsiz",
    recovered: "Hastalığı atlattı",
    illness_pain: "Hasta ve bitkin hissediyor",
    age_health_unpaid: "Sağlık giderini karşılayamadı",
    life_purpose: "Amacına doğru ilerliyor",
    aimlessness: "Amacında ilerleme yok",
    goal_milestone: "Amacında kilometre taşına ulaştı",
    goal_lost: "Amacı kayboldu",
    goal_complete: "Amacına ulaştı",
    new_life_goal: "Yeni bir amaç edindi",
    counseling: "Destek aldı",
    crisis_struggle: "Vazgeçmemeye karar verdi",
    ordered_item: "Sipariş verdi",
    new_job: "Yeni işe girdi",
    career_stay: "Mesleğinde devam etmeye karar verdi",
    career_change: "Alan değiştirmeye karar verdi",
    holiday: "Resmî tatil",
    weekend: "Hafta sonu",
    net_outage: "Bağlantı sorunlu",
    world_bull: "Piyasalar yükselişte",
    world_bear: "Piyasalar düşüşte",
    world_inflation: "Fiyatlar sert arttı",
    world_outage: "Ağ kesintisi, bağlantı zor",
    world_festival: "Çevrimiçi festival havası",
    world_weather: "Hava uyarısı; evde kalma eğilimi",
    world_trend: "Yeni dijital moda dalgası",
    world_news: "Dünyada bir şeyler oluyor",
  };

  const PET_CAUSE_TR = {
    neglect: "bakımsızlık",
    "bakımsızlık": "bakımsızlık",
    old_age: "yaşlılık",
    natural: "doğal",
    "doğal": "doğal",
  };

  /* Makine adı: boşluksuz, yalnız a-z 0-9 _ */
  function looksMachine(s) {
    return /^[a-z0-9_]+$/.test(String(s || ""));
  }
  function humanize(s) {
    const t = String(s || "").replace(/_/g, " ").trim();
    return t ? t.charAt(0).toLocaleUpperCase("tr-TR") + t.slice(1) : "";
  }

  /** Günlük satırı: atom id / bozuk niyet yazısını insanileştir. */
  function polishEpisodeText(s) {
    let t = String(s || "").trim();
    if (!t) return "";
    t = t.replace(/\bUyku hazirlik\b/gi, "Uykuya hazırlık");
    t = t.replace(/\bhazirlik\b/gi, "hazırlık");
    t = t.replace(/\(([a-z][a-z0-9_]*)\)/g, (_, id) =>
      ATOM_TR[id] ? "(" + ATOM_TR[id] + ")" : ""
    );
    t = t
      .replace(/\s+/g, " ")
      .replace(/\s+([,.!?:;])/g, "$1")
      .replace(/\(\s*\)/g, "")
      .replace(/\s+\)/g, ")")
      .trim();
    return censorIntimate(t);
  }

  /* Ürün: yalnız cinsel/mahrem açık anlatım UI'da örtülür; başka soft sansür yok. */
  const INTIMATE_RE =
    /\b(seks(?:üel|uel)?|cinsel\s+ilişki|cinsel\s+birliktelik|porn(?:o|ografi)?|mast[uü]rbasyon|orgazm|vajina|penis|amc[ıi]k|yarrak|sik(?:mek|ti|er|eyim)?|fuck(?:ing)?|sex|nude|naked|blowjob|handjob|anal)\b/gi;

  function censorIntimate(s) {
    const t = String(s == null ? "" : s);
    if (!t) return t;
    if (!INTIMATE_RE.test(t)) {
      INTIMATE_RE.lastIndex = 0;
      return t;
    }
    INTIMATE_RE.lastIndex = 0;
    return t.replace(INTIMATE_RE, "•••").replace(/\s{2,}/g, " ").trim();
  }

  function looksHostAtomDump(s) {
    const t = String(s || "").trim();
    if (!t) return false;
    if (/\([a-z][a-z0-9_]*\)/.test(t)) return true;
    return (
      /^(Dinlendi|Hobisiyle ilgilendi|Bakım yaptı|Sosyal zaman ayırdı|Uykuya geçti|Uykuya hazırlandı|Eğlence molası verdi)\b/i.test(
        t
      ) && t.length < 90
    );
  }

  function sniffJournalKind(rawKind, title) {
    let kind = KIND_JOURNAL[rawKind] || "diger";
    const t = String(title || "").toLocaleLowerCase("tr-TR");
    if (/günlüğüne|günlük tut|günlük yaz/.test(t)) return "dusunce";
    if (/sehpayı siliyor|sehpa sil|yatağı topl|masayı topl|lavaboyu sil|dolap ayık/.test(t)) return "bakim";
    if (rawKind !== "agenda" && kind !== "diger") return kind;
    if (/uyu(du|maya|kuya)|uyku|yattı|yatağa geç|şekerleme|kestir/.test(t)) return "uyku";
    if (/yemek|kahvalt|öğle|akşam yedi|yed[iı]|salata|porsiyon|stoktan/.test(t)) return "yemek";
    if (/duş|banyo|diş|cilt|bakım/.test(t)) return "bakim";
    if (/yazış|sohbet|telefon|arkadaş|mesaj/.test(t)) return "sosyal";
    if (/dizi|film|kitap|okuy|müzik|eğlen|gevşe/.test(t)) return "eglence";
    return kind;
  }

  /** Başlık + satırlar: not öne, host atom dökümü arkaya/at. */
  function polishJournalPayload(title, lines) {
    let t = polishEpisodeText(title);
    let ls = (Array.isArray(lines) ? lines : [])
      .map((x) => polishEpisodeText(x))
      .filter(Boolean);

    if (looksHostAtomDump(t)) {
      const human = ls.find((l) => l.length > 24 && !looksHostAtomDump(l));
      if (human) {
        ls = ls.filter((l) => l !== human);
        t = human;
      }
    }

    const titleFold = t.toLocaleLowerCase("tr-TR");
    ls = ls.filter((l) => {
      const lf = l.toLocaleLowerCase("tr-TR");
      if (lf === titleFold) return false;
      if (looksHostAtomDump(l) && (titleFold.includes(lf.slice(0, 12)) || lf.length < 50))
        return false;
      if (titleFold.includes(lf) || lf.includes(titleFold)) {
        if (l.length <= t.length) return false;
      }
      return true;
    });

    return { title: t || "Olay", lines: ls };
  }

  /** Gezinme kartı: modelin yazdığı satırlar olduğu gibi kalır, yalnız host satırları düzeltilir. */
  function surfJournalPayload(title, lines, written) {
    const t = polishEpisodeText(title);
    const ls = [];
    (Array.isArray(lines) ? lines : []).forEach((x) => {
      const raw = String(x == null ? "" : x).trim();
      if (!raw) return;
      if (!written || written.has(raw)) ls.push(censorIntimate(raw));
      else ls.push(...polishJournalPayload(t, [raw]).lines);
    });
    return { title: t || "Olay", lines: ls };
  }

  const COMPUTER_ATOMS = ["pc_surf", "mail", "ders", "pc_is", "urun_incele"];
  const PHONE_ATOMS = ["scroll", "yatakta_tel", "tel_chat"];

  function archetypeTr(a) {
    const raw = String(a == null ? "" : a).trim();
    if (!raw) return null;
    const k = raw.toLowerCase();
    if (ARCHETYPE_TR[k]) return ARCHETYPE_TR[k];
    return looksMachine(k) ? humanize(raw) : raw;
  }

  function lifeStageTr(s) {
    const raw = String(s == null ? "" : s).trim();
    if (!raw) return null;
    const k = raw.toLowerCase();
    if (LIFE_STAGE_TR[raw]) return LIFE_STAGE_TR[raw];
    if (LIFE_STAGE_TR[k]) return LIFE_STAGE_TR[k];
    return looksMachine(k) ? humanize(raw) : raw;
  }

  function atomsTr(atoms) {
    return (Array.isArray(atoms) ? atoms : [])
      .map((a) => ATOM_TR[String(a)] || null)
      .filter(Boolean);
  }

  function placeTr(place) {
    const raw = String(place == null ? "" : place).trim();
    if (!raw) return "";
    const p = raw.toLowerCase();
    return PLACE_TR[p] || raw;
  }

  function intentTr(intent, atoms, place) {
    const raw = String(intent == null ? "" : intent).trim();
    const k = raw.toLowerCase();
    if (k === "out") {
      const pl = placeTr(place);
      if (pl) return `Dışarıda · ${pl}`;
      const fromAtoms = atomsTr(atoms);
      if (fromAtoms.length) return `Dışarıda · ${humanize(fromAtoms[0])}`;
      return "Dışarıda";
    }
    /* hobi/leisure kaba kova; asıl hareket atomda. İş/uyku gibi belirli niyetler atomu ezmesin. */
    if (k === "hobi" || k === "hobby" || k === "leisure" || k === "fun" || k === "eglence") {
      const fromAtoms = atomsTr(atoms);
      if (fromAtoms.length) return humanize(fromAtoms[0]);
    }
    if (k && INTENT_TR[k]) return INTENT_TR[k];
    /* Serbest Türkçe metin (LLM) → olduğu gibi */
    if (raw && !looksMachine(k)) return raw;
    const fromAtoms = atomsTr(atoms);
    if (fromAtoms.length) return humanize(fromAtoms[0]);
    if (raw) return humanize(raw);
    return "Bir şeyler yapıyor";
  }

  // Planlayıcının gerekçelerini eski günlüklerde de kullanıcıya gösterme.
  const plannerPhrases = [
    /ritim (?:rutin|plan|veri|kural|parametre)|ritm(?:ime|ine) göre/,
    /(?:ritmim|ritmi|rutinim|rutini) (?:gereği|uyarınca)|rutin(?:ime|ine) göre/,
    /(?:uyku|uyanma|yemek) (?:bloğu|penceresi)/,
    /(?:tokluk|enerji|sosyallik|uyku|ihtiyaç) (?:puanım|değerim|eşiği|barım)/,
    /(?:planlayıcı|simülasyon|sistem) (?:gereği|kural|ayarı|tarafından)/,
    /start_min|dur_min|block_id|rhythm\./,
  ];

  function plannerExplanation(value) {
    const t = String(value || "").toLocaleLowerCase("tr-TR").replace(/\s+/g, " ");
    return plannerPhrases.some((pattern) => pattern.test(t));
  }

  function thoughtTr(id, label) {
    if (plannerExplanation(label)) return "";
    const lab = String(label == null ? "" : label).trim();
    const tid = String(id == null ? "" : id).trim();
    let out = "";
    if (lab && !looksMachine(lab)) out = lab;
    else if (tid && THOUGHT_TR[tid]) out = THOUGHT_TR[tid];
    else if (/^mourning_/.test(tid)) out = "Yakınını kaybetti";
    else if (lab && THOUGHT_TR[lab]) out = THOUGHT_TR[lab];
    else out = lab ? humanize(lab) : tid ? humanize(tid) : "";
    return censorIntimate(out);
  }

  // Host olay kodları (episode.ref) → kısa Türkçe etiket. Sunucu metin basmaz; sözlük burada.
  const WORLD_REF_TR = {
    rebirth: "Yeni biri aramıza katıldı",
    sleep_collapse: "Uykusuzluktan bayıldı",
    no_food_money: "Yemek parası kalmadı",
    rent_overdue: "Kira gecikti",
    distress_sale: "Para sıkıntısıyla eşya sattı",
    pet_died: "Evcil hayvanı öldü",
    retired: "Emekli oldu",
    job_search_ready: "İş arayışına hazır",
    career_fired: "İşten çıkarıldı",
    career_hired: "Yeni işe başladı",
    career_promotion: "Terfi etti",
    career_change: "Alan değiştirmeye karar verdi",
    career_quit: "İşinden ayrıldı",
    career_stay: "Mesleğinde devam etmeye karar verdi",
    life_goal_dropped: "Yaşam amacından vazgeçti",
    life_goal_rest: "Bir süre amaçsız kalmaya karar verdi",
    life_goal_new: "Yeni yaşam amacı",
    life_goal_done: "Yaşam amacını tamamladı",
    life_goal_lost: "Yaşam amacı kayboldu",
    life_goal_milestone: "Kilometre taşı",
    crisis_end_life: "Yaşamını yitirdi",
    crisis_struggle: "Toparlanmaya karar verdi",
    order_placed: "Sipariş verdi",
  };

  const MOURNING_REL_TR = {
    close: "Yakın arkadaşını kaybetti",
    friend: "Arkadaşını kaybetti",
    acquaintance: "Bir tanıdığını kaybetti",
  };

  function refLabel(ref) {
    if (!ref) return "";
    const s = String(ref);
    if (WORLD_REF_TR[s]) return WORLD_REF_TR[s];
    if (s.startsWith("life_stage:")) return "Yaşam evresi değişti: " + (lifeStageTr(s.slice(11)) || s.slice(11));
    if (s.startsWith("birthday:")) return s.slice(9) + ". yaşına girdi";
    if (s.startsWith("mourning:")) return MOURNING_REL_TR[s.slice(9)] || "Yakınını kaybetti";
    if (s.startsWith("savings_goal_set:")) {
      const price = Number(s.slice(17));
      return Number.isFinite(price) && price > 0
        ? "Birikim hedefi koydu (" + price.toLocaleString("tr-TR") + " ₺)"
        : "Birikim hedefi koydu";
    }
    return "";
  }

  /* Episode: host olayı ref (sözlük etiketi) + LLM yükü (başlık/ad/gerekçe) birleşimi */
  function episodeText(e) {
    if (!e) return "";
    const label = refLabel(e.ref);
    const text = String(e.text || "").trim();
    const joined = label && text ? label + ": " + text : text || label;
    return censorIntimate(joined);
  }

  /* Duvar kaydı türü → kısa Türkçe başlık (sunucu yalnız LLM yükünü yazar) */
  const WALL_KIND_TR = {
    world_news: "Haber",
    career_hired: "Yeni iş",
    career_promotion: "Terfi",
    life_goal_new: "Yeni yaşam amacı",
    life_goal_done: "Amacına ulaştı",
    life_goal_lost: "Amacı kayboldu",
    order: "Sipariş",
    yearly: "Yıllık bölüm",
  };

  function wallText(w) {
    const text = String(w.text || w.body || "").trim();
    const label = WALL_KIND_TR[w.kind] || "";
    const joined = label && text ? label + ": " + text : text;
    return censorIntimate(joined);
  }

  const KIND_JOURNAL = {
    world: "diger",
    feed: "sosyal",
    dm: "sosyal",
    sleep: "uyku",
    work: "is",
    is: "is",
    career: "is",
    food: "yemek",
    meal: "yemek",
    yemek: "yemek",
    bakim: "bakim",
    banyo: "bakim",
    health: "bakim",
    surf: "gezinme",
    shop: "alisveris",
    order: "alisveris",
    gamble: "diger",
    rent: "diger",
    invest: "diger",
    luxury: "diger",
    thought: "dusunce",
    fun: "eglence",
    social: "sosyal",
    sosyal: "sosyal",
    birthday: "diger",
    rebirth: "diger",
    life_goal: "diger",
    goal: "diger",
    crisis: "diger",
    mourning: "diger",
    pet: "bakim",
    digest: "diger",
    weekly: "diger",
    yearly: "diger",
    out: "disari",
    agenda: "diger",
    fun: "eglence",
    sleep: "uyku",
    nap: "uyku",
  };

  /* world_sim._log_econ kind → ekonomi kategorisi (eşleşmeyen → diğer) */
  const KIND_ECO = {
    food: "yemek",
    food_cheap: "yemek",
    meal: "yemek",
    wage: "is",
    salary: "is",
    work: "is",
    pension: "is",
    work_skipped: "is",
    rent: "kira",
    rent_late_fee: "kira",
    rent_late_paid: "kira",
    shop: "market",
    order: "siparis",
    life_goal_purchase: "siparis",
    gambling: "diger",
    gamble: "diger",
    lux: "diger",
    sub: "diger",
  };

  const HUE = {
    Mira: 45,
    Sena: 30,
    Kaan: 190,
    Lara: 320,
    Ege: 210,
    Nila: 150,
    Aras: 280,
    Deniz: 200,
  };

  function hueOf(name, fallback) {
    if (HUE[name] != null) return HUE[name];
    let h = 0;
    const s = String(name || "");
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 360;
    return fallback != null ? fallback : h;
  }

  function clockFromMinute(m) {
    m = ((Number(m) || 0) % 1440 + 1440) % 1440;
    const h = Math.floor(m / 60);
    const mi = m % 60;
    return String(h).padStart(2, "0") + ":" + String(mi).padStart(2, "0");
  }

  /* Gün başı (dakika 0) kararları saat yerine açıkça etiketlenir */
  function timeLabel(minute) {
    return (Number(minute) || 0) === 0 ? "Gün başı" : clockFromMinute(minute);
  }

  function formatDayLabel(day, todayIso) {
    if (!day) return "—";
    if (todayIso && day === todayIso) return "Bugün";
    try {
      const d = new Date(day + "T12:00:00");
      if (!Number.isNaN(d.getTime())) {
        return d.toLocaleDateString("tr-TR", {
          day: "numeric",
          month: "long",
          year: "numeric",
        });
      }
    } catch (_) {}
    return String(day);
  }

  function agoFrom(day, minute, todayIso, nowMin) {
    if (!day) return "";
    if (todayIso && day === todayIso) {
      const diff = Math.max(0, (Number(nowMin) || 0) - (Number(minute) || 0));
      if (diff < 60) return diff + " dk";
      return Math.floor(diff / 60) + " sa";
    }
    return formatDayLabel(day, todayIso);
  }

  /* Hub token: window.DESP_HUB_TOKEN → ?token= (adres) → sessionStorage */
  const TOKEN_KEY = "desp_hub_token";
  function hubToken() {
    let t = "";
    try {
      if (window.DESP_HUB_TOKEN) t = String(window.DESP_HUB_TOKEN);
    } catch (_) {}
    if (!t) {
      try {
        t = new URLSearchParams(window.location.search).get("token") || "";
      } catch (_) {}
    }
    try {
      if (t) window.sessionStorage.setItem(TOKEN_KEY, t);
      else t = window.sessionStorage.getItem(TOKEN_KEY) || window.localStorage.getItem(TOKEN_KEY) || "";
    } catch (_) {}
    return String(t || "").trim();
  }

  /* Kişisel izleme: ?view= (adres) → localStorage; yalnız o Desp görünür */
  const VIEWER_KEY = "desp_viewer_token";
  function viewerToken() {
    let v = "";
    try {
      v = new URLSearchParams(window.location.search).get("view") || "";
    } catch (_) {}
    try {
      if (v) window.localStorage.setItem(VIEWER_KEY, v);
      else v = window.localStorage.getItem(VIEWER_KEY) || "";
    } catch (_) {}
    return String(v || "").trim();
  }

  function forgetViewer() {
    try {
      window.localStorage.removeItem(VIEWER_KEY);
    } catch (_) {}
  }

  function withToken(path) {
    let u = String(path);
    const t = hubToken();
    if (t && !/[?&]token=/.test(u)) {
      u += (u.indexOf("?") >= 0 ? "&" : "?") + "token=" + encodeURIComponent(t);
    }
    const v = viewerToken();
    if (v && !/[?&]view=/.test(u)) {
      u += (u.indexOf("?") >= 0 ? "&" : "?") + "view=" + encodeURIComponent(v);
    }
    return u;
  }

  /* Kurulum istisnası (K9): isim kapısı. Gövde + durum döner, hata fırlatmaz. */
  async function claimRequest(token, name) {
    const path = "/api/claim/" + encodeURIComponent(token);
    const init = { headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (name != null) {
      init.method = "POST";
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify({ name: String(name) });
    }
    let r;
    try {
      r = await fetch(path, init);
    } catch (_) {
      return { status: 0, body: { error: "network" } };
    }
    let body = {};
    try {
      body = await r.json();
    } catch (_) {}
    return { status: r.status, body: body || {} };
  }

  /* Kullanıcıya teknik kod yok — yaşam dili. Ayrıntı console'da. */
  const MSG_401 =
    "Bu sayfa açılmadı. Sahiplenme sonrası aldığın kişisel izleme bağlantısıyla dene.";

  const MSG_VIEW_401 =
    "Kişisel bağlantı tanınmıyor. Desp’ini sahiplenirken aldığın izleme bağlantısıyla aç.";

  const MSG_QUIET = "Şu an sessiz. Biraz sonra yeniden dene.";

  async function fetchJson(path) {
    const token = hubToken();
    const headers = { Accept: "application/json" };
    if (token) headers.Authorization = "Bearer " + token;
    let r;
    try {
      r = await fetch(withToken(path), {
        credentials: "same-origin",
        headers,
      });
    } catch (e) {
      console.warn("DESP network", path, e);
      const err = new Error(MSG_QUIET);
      err.network = true;
      throw err;
    }
    if (r.status === 401) {
      const viewOnly = !token && viewerToken();
      const err = new Error(viewOnly ? MSG_VIEW_401 : MSG_401);
      err.status = 401;
      err.badView = !!viewOnly;
      throw err;
    }
    if (!r.ok) {
      console.warn("DESP http", r.status, path);
      const err = new Error(MSG_QUIET);
      err.status = r.status;
      throw err;
    }
    return r.json();
  }

  function mapTraits(traits) {
    if (!traits) return [];
    if (Array.isArray(traits)) {
      return traits.map((t) => ({
        k: TRAIT_API[t.k] || t.k,
        v: Number(t.v) || 0,
      }));
    }
    return Object.entries(traits).map(([k, v]) => ({
      k: TRAIT_API[k] || k,
      v: Number(v) || 0,
    }));
  }

  function mapThoughts(raw) {
    if (!raw || !raw.length) return [];
    return raw
      .map((t) => {
        if (typeof t === "string") {
          const label = thoughtTr(null, t);
          return label
            ? { label, delta: 0, daysLeft: null, id: looksMachine(t) ? t : null }
            : null;
        }
        if (!t || typeof t !== "object") return null;
        const label = thoughtTr(t.id, t.label || t.text || "");
        if (!label) return null;
        return {
          label,
          delta: Number(t.delta) || 0,
          daysLeft: t.days_left != null ? Number(t.days_left) : null,
          id: t.id || null,
        };
      })
      .filter(Boolean);
  }

  function mapStoriesFromFeed(feed, meName, limit) {
    const cap = limit != null ? limit : 12;
    const by = new Map();
    (feed || []).forEach((f) => {
      if (!f || !f.who || by.has(f.who)) return;
      by.set(f.who, {
        who: f.who,
        self: f.who === meName,
        seen: false,
        hue: f.hue != null ? f.hue : hueOf(f.who),
        image_url: f.image_url || null,
        text: censorIntimate(f.caption || ""),
      });
    });
    const list = Array.from(by.values());
    list.sort((a, b) => (a.self === b.self ? 0 : a.self ? -1 : 1));
    return list.slice(0, cap);
  }

  function mapPastPets(raw, todayIso) {
    return (raw || []).map((p) => {
      const causeRaw = p.cause_of_death || p.cause || "";
      const cause = causeRaw
        ? PET_CAUSE_TR[causeRaw] ||
          (looksMachine(causeRaw) ? humanize(causeRaw).toLocaleLowerCase("tr-TR") : String(causeRaw))
        : "doğal";
      return {
        name: p.name || "Evcil",
        species: p.species || p.kind || "—",
        cause,
        deathDay: formatDayLabel(p.death_day || p.day, todayIso),
      };
    });
  }

  function mapCompletedGoals(raw, todayIso) {
    return (raw || []).map((g) => ({
      title: g.title || g.label || "Amaç",
      day: formatDayLabel(g.day, todayIso),
      why: g.why || null,
    }));
  }

  function mapAlerts(raw) {
    return (raw || []).map((a) => ({
      level:
        a.level === "bad" || a.level === "kotu"
          ? "kotu"
          : a.level === "info"
            ? "info"
            : "uyarı",
      text: a.text || "",
    }));
  }

  function mapChannel(ch) {
    if (ch === "phone" || ch === "telefon") return "telefon";
    if (ch === "pc" || ch === "bilgisayar") return "bilgisayar";
    return ch || null;
  }

  function mapAiChannel(ai) {
    if (ai === "tel_chat" || ai === "phone" || ai === "chat") return "telefon";
    if (ai === "pc_surf" || ai === "pc" || ai === "surf") return "bilgisayar";
    return null;
  }

  /* Hero satırı: ai none / bilinmeyen → null (tire değil, gizle) */
  function nowChannelLabel(ai, atoms) {
    let ch = mapAiChannel(ai);
    const list = Array.isArray(atoms) ? atoms : [];
    if (ai === "surf" && !list.some((a) => COMPUTER_ATOMS.includes(a)) && list.some((a) => PHONE_ATOMS.includes(a)))
      ch = "telefon";
    if (ch === "telefon") return "telefonda";
    if (ch === "bilgisayar") return "bilgisayarda";
    return null;
  }

  function pct(v) {
    const n = Number(v);
    if (!Number.isFinite(n)) return 0;
    return Math.max(0, Math.min(100, Math.round(n <= 1 ? n * 100 : n)));
  }

  function mapSavingsGoal(raw) {
    if (!raw || typeof raw !== "object") return null;
    const target =
      Number(raw.target_price) || Number(raw.target) || Number(raw.price) || 0;
    const item = raw.item || raw.label || raw.title || "";
    if (!item && target <= 0) return null;
    let saved = Number(raw.saved);
    if (!Number.isFinite(saved)) {
      const p = Number(raw.progress);
      saved = Number.isFinite(p) && target > 0 ? Math.round(target * (p <= 1 ? p : p / 100)) : 0;
    }
    saved = Math.max(0, target > 0 ? Math.min(target, saved) : saved);
    return {
      item: item || "Birikim",
      label: item || "Birikim",
      target,
      saved,
      shop: raw.shop || null,
      reason: raw.reason || null,
      progress: target > 0 ? Math.max(0, Math.min(100, Math.round((100 * saved) / target))) : 0,
    };
  }

  function mapPet(raw) {
    if (!raw || typeof raw !== "object" || raw.alive === false) return null;
    const hasHunger = raw.hunger != null && raw.hunger !== "";
    const hasAff = raw.affection != null && raw.affection !== "";
    const hunger = hasHunger ? pct(raw.hunger) : null;
    const affection = hasAff ? pct(raw.affection) : null;
    /* Sunucuda hunger = tokluk (yüksek = iyi) */
    const parts = [hunger, affection].filter((v) => v != null);
    let care = parts.length
      ? Math.round(parts.reduce((s, v) => s + v, 0) / parts.length)
      : Number.isFinite(Number(raw.care))
        ? Math.round(Number(raw.care))
        : 50;
    let mood = raw.mood || raw.state || "";
    if (!mood) {
      if (hunger != null && hunger < 35) mood = "aç";
      else if (affection != null && affection < 35) mood = "ilgi bekliyor";
      else if (parts.length && care >= 60) mood = "mutlu";
      else mood = parts.length ? "idare ediyor" : "—";
    }
    return {
      name: raw.name || "Evcil",
      species: raw.species || raw.kind || "—",
      stage: raw.stage || raw.life_stage || "—",
      mood,
      care,
      hunger,
      affection,
    };
  }

  function mapCareer(raw, ag) {
    const retiredFlag = !!(ag && ag.retired);
    const status = raw && raw.status ? String(raw.status) : "";
    if (retiredFlag || status === "retired") {
      const tier = Number(raw && (raw.tier || raw.level)) || 1;
      return {
        status: "retired",
        title: "Emekli",
        former: raw ? careerTitle(raw) : "",
        employer: (raw && raw.employer) || "",
        shift: (raw && raw.shift) || "",
        level: tier,
        xp: Math.round(Number(raw && raw.xp) || 0),
        next: 0,
      };
    }
    if (!raw || status === "pending" || status === "none") return null;
    if (status === "unemployed") {
      const tier = Number(raw.tier || raw.level) || 1;
      return {
        status: "unemployed",
        title: "İşsiz",
        former: careerTitle(raw),
        employer: raw.employer || "",
        shift: raw.shift || "",
        level: tier,
        xp: Math.round(Number(raw.xp) || 0),
        next: 0,
        days: Number(raw.unemployed_days) || 0,
      };
    }
    const title = careerTitle(raw);
    if (!title && raw.pending_reason) return null;
    if (!title) return null;
    const tier = Number(raw.tier || raw.level) || 1;
    const xp = Math.round(Number(raw.xp) || 0);
    /* career_model.XP_THRESHOLDS: kademe i+1 için gereken XP */
    const thresholds = [0, 60, 180, 400, 800];
    let next = Number(raw.next_xp);
    if (!Number.isFinite(next) || next <= 0) {
      next = tier < thresholds.length ? thresholds[tier] : Math.max(xp, thresholds[thresholds.length - 1]);
    }
    next = Math.max(1, Math.round(next));
    const cleanDesc = String(raw.description || "")
      .replace(/\bkurgusal\s+bir\s+/gi, "")
      .replace(/\bkurgusal\s+/gi, "")
      .trim();
    return {
      status: "employed",
      title,
      roleTitle: raw.title || title,
      former: "",
      level: tier,
      tiers: Array.isArray(raw.tier_names) ? raw.tier_names : [],
      xp,
      next,
      employer: raw.employer || "—",
      field: raw.field || "",
      description: cleanDesc,
      shift: raw.shift || "gündüz",
      fitReason: String(raw.fit_reason || "").trim().slice(0, 120) || null,
    };
  }

  function careerTitle(raw) {
    const names = Array.isArray(raw.tier_names) ? raw.tier_names : [];
    const tier = Number(raw.tier || raw.level) || 1;
    if (names.length) {
      const idx = Math.max(0, Math.min(names.length - 1, tier - 1));
      if (names[idx]) return String(names[idx]);
    }
    return String(raw.title || "");
  }

  /* personality.describe_traits: zaten Türkçe sıfat dizisi */
  function mapDescriptors(raw) {
    if (!Array.isArray(raw)) return [];
    const seen = new Set();
    return raw
      .map((d) => String(d == null ? "" : d).trim())
      .filter((d) => {
        if (!d || seen.has(d)) return false;
        seen.add(d);
        return true;
      })
      .slice(0, 6);
  }

  /* personality.punch_line / identity paragraphs */
  function mapPunchLine(raw, descriptors, paragraphs) {
    const fromParas = Array.isArray(paragraphs)
      ? paragraphs.map((p) => String(p || "").trim()).filter(Boolean)
      : [];
    if (fromParas.length) return fromParas[0].slice(0, 220);
    const given = String(raw == null ? "" : raw).trim();
    if (given) return given.slice(0, 220);
    const d = mapDescriptors(descriptors);
    if (!d.length) return "Dengeli ve orta halli biri.";
    return d[0].charAt(0).toLocaleUpperCase("tr-TR") + d[0].slice(1) + (d[0].endsWith(".") ? "" : ".");
  }

  function mapIdentityParagraphs(raw) {
    if (!Array.isArray(raw)) return [];
    return raw.map((p) => String(p || "").trim()).filter(Boolean).slice(0, 6);
  }

  function mapIdentitySpectrum(raw) {
    if (!Array.isArray(raw)) return [];
    return raw
      .map((r) => {
        if (!r || typeof r !== "object") return null;
        const v = Number(r.v);
        return {
          key: String(r.key || ""),
          label: String(r.label || TRAIT_API[r.key] || r.key || ""),
          low: String(r.low || ""),
          high: String(r.high || ""),
          v: Number.isFinite(v) ? Math.max(0, Math.min(1, v)) : 0.5,
          lean: r.lean === "low" || r.lean === "high" ? r.lean : "mid",
          phrase: String(r.phrase || "").trim(),
          strong: !!r.strong,
        };
      })
      .filter(Boolean)
      .slice(0, 8);
  }

  function mapPassions(raw) {
    if (!Array.isArray(raw)) return [];
    return raw.map((p) => String(p || "").trim()).filter(Boolean);
  }

  function mapSleep(raw) {
    if (!raw || typeof raw !== "object") return null;
    const debt = Number(raw.debt);
    const eff = raw.efficiency;
    return {
      efficiency: eff == null || eff === "" ? null : Number(eff),
      debt: Number.isFinite(debt) ? debt : 0,
      collapse: !!raw.collapse,
      asleep: raw.asleep != null ? Number(raw.asleep) : null,
      day: raw.day || null,
    };
  }

  /* ---- "Daha fazla" sayfaları için ek görünüm alanları ---- */
  function capTr(s) {
    const t = String(s == null ? "" : s).trim();
    return t ? t.charAt(0).toLocaleUpperCase("tr-TR") + t.slice(1) : "";
  }
  function tl(n) {
    return Math.round(Number(n) || 0).toLocaleString("tr-TR") + " ₺";
  }
  function hoursText(h) {
    const mins = Math.round((Number(h) || 0) * 60);
    const hh = Math.floor(mins / 60);
    const mm = mins % 60;
    if (!hh) return mm + " dakika";
    return mm ? `${hh} saat ${mm} dakika` : `${hh} saat`;
  }
  function shortDay(day, todayIso) {
    if (!day) return "";
    if (todayIso && day === todayIso) return "Bugün";
    const d = new Date(day + "T12:00:00");
    if (Number.isNaN(d.getTime())) return String(day);
    if (todayIso) {
      const t = new Date(todayIso + "T12:00:00");
      if (Math.round((t - d) / 86400000) === 1) return "Dün";
    }
    return d.toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });
  }

  const PASSION_TR = {
    muzik: "Müzik", spor: "Spor", kitap: "Kitap", dizi: "Dizi", cizim: "Çizim",
    yuruyus: "Yürüyüş", kosu: "Koşu", fotograf: "Fotoğraf", gunluk: "Günlük yazmak",
    hikaye: "Hikâye", hikaye_yaz: "Hikâye yazmak", enstruman: "Enstrüman çalmak",
    yazi: "Yazı", sohbet: "Sohbet", oyun: "Oyun", disari: "Dışarı çıkmak",
  };

  const GOAL_ACT_TR = {
    kitap: "kitap okuma", yatakta_oku: "kitap okuma", ders: "ders çalışma", egzersiz: "egzersiz",
    yoga: "yoga", dans: "dans", enstruman: "enstrüman çalma", cizim: "çizim",
    hikaye_yaz: "hikâye yazma", gunluk: "günlük tutma", nefes: "nefes egzersizi", sudoku: "sudoku",
    bilmece: "bilmece", disari: "dışarı çıkma", foto_arsiv: "fotoğraf arşivi", turnuva: "turnuva",
    pc_surf: "bilgisayarda çalışma", mail: "yazışma", muzik: "müzik dinleme",
    yatakta_muzik: "müzik dinleme", dinlen: "dinlenme", ortak_oyku: "ortak öykü yazma",
    cilt_bakim: "cilt bakımı", gardrop_ayikla: "dolap düzenleme", tel_chat: "arkadaşlarla yazışma",
    dizi: "dizi izleme",
  };
  const GOAL_LEGACY = {
    career_peak: "tier", grand_purchase: "money", bond_goal: "bond",
    mastery_project: "catalog_minutes", stability: "health",
  };

  function goalView(g, ag, career, bonds, names) {
    const raw = String(g.measure || g.kind || "");
    const m = GOAL_LEGACY[raw] || raw;
    const t = g.target && typeof g.target === "object" ? g.target : {};
    const v = Number(t.value != null ? t.value : t.price || t.tier || t.bond_min || t.health_min) || 0;
    const out = {
      measure: m,
      status: g.status || "active",
      days: Number(g.days_active) || 0,
      stalled: Number(g.days_since_progress) || 0,
      area: "", target: "", now: "", goal: "", prize: "",
    };
    if (m === "tier") {
      const tiers = (career && career.tiers) || [];
      const want = tiers[v - 1] || `${v}. kademe`;
      Object.assign(out, {
        area: "Kariyer",
        target: `İşinde yükselip ${want} unvanına ulaşmak`,
        now: (career && career.title) || "—",
        goal: want,
      });
    } else if (m === "money") {
      const price = Number(t.price) || v;
      Object.assign(out, {
        area: "Birikim",
        target: t.item ? `${tl(price)} biriktirip ${t.item} almak` : `${tl(price)} biriktirmek`,
        now: tl(ag.money),
        goal: tl(price),
        prize: t.item ? `${capTr(t.item)} onun olur` : "",
      });
    } else if (m === "bond") {
      const b = (bonds || []).find((x) => x && x.peer === t.peer_id);
      const who = (b && b.peer_name) || names[t.peer_id] || "Bir arkadaşı";
      Object.assign(out, {
        area: "Arkadaşlık",
        target: `${who} ile yakınlığını ${v} puana çıkarmak`,
        now: `${Math.max(0, Number(b && (b.peer_bond != null ? b.peer_bond : b.bond)) || 0)} puan`,
        goal: `${v} puan`,
      });
    } else if (m === "catalog_minutes") {
      const need = v || (Number(t.hours_needed) || 0) * 60;
      const done = Number(t.minutes_done) || (Number(t.hours_done) || 0) * 60;
      const acts = [...new Set((t.atoms || []).map((a) => GOAL_ACT_TR[a]).filter(Boolean))];
      const hrs = Math.round(need / 60);
      Object.assign(out, {
        area: "Alışkanlık",
        target: acts.length
          ? `Toplam ${hrs} saatini şuna ayırmak: ${acts.join(", ")}`
          : `Bu uğraşa toplam ${hrs} saat ayırmak`,
        now: done ? hoursText(done / 60) : "Henüz başlamadı",
        goal: `${hrs} saat`,
      });
    } else if (m === "health") {
      Object.assign(out, {
        area: "Sağlık",
        target: `Sağlığını ${v || 70} puana çıkarmak`,
        now: `${Math.round(Number(ag.health) || 0)} / 100`,
        goal: `${v || 70} / 100`,
      });
    } else if (m === "debt") {
      Object.assign(out, {
        area: "Borç",
        target: v > 0 ? `Borcunu ${tl(v)} seviyesine indirmek` : "Borcunu tamamen kapatmak",
        now: tl(ag.debt),
        goal: tl(v),
      });
    }
    return out;
  }

  /* Hesap hareketi: [kategori, başlık, açıklama] */
  function bankRow(e) {
    const k = String(e.kind || "");
    const note = String(e.note || "").trim();
    const detail = String(e.detail || "").trim();
    const after = note.includes(":") ? capTr(note.slice(note.indexOf(":") + 1)) : "";
    const parts = detail.split(" · ").filter(Boolean);
    const row = (cat, name, sub, extra) => Object.assign({ cat, name: censorIntimate(name), sub: censorIntimate(sub || "") }, extra || {});
    if (k === "work") {
      const mm = note.match(/^([\d.]+) sa(?: · (.*))?/);
      const perf = (detail.match(/%(\d+)/) || [])[1];
      return row("is", "Maaş", [mm ? hoursText(mm[1]) : "", mm && mm[2], perf ? `verim %${perf}` : ""].filter(Boolean).join(" · "));
    }
    if (k === "pension") return row("is", "Emekli maaşı", "Günlük ödeme");
    if (k === "income_tax") return row("vergi", "Gelir vergisi", "Maaştan önceden kesildi", { off: true });
    if (k === "invest_gain_tax") return row("vergi", "Yatırım kazancı vergisi", "Çekilen tutardan kesildi", { off: true });
    if (k === "portfolio_fee") return row("yatirim", "Yatırım yönetim ücreti", "Yatırım hesabından kesildi", { off: true });
    if (k === "food" || k === "food_cheap") {
      if (note === "acil atıştırmalık") return row("yemek", "Acil atıştırmalık", "Çok acıktığı için aldı");
      const keep = parts.filter((p) => p !== "yolda" && p !== "anında yendi");
      return row("yemek", after || capTr(note) || "Yemek", keep.join(" · ") || "Yemek");
    }
    if (k === "food_debt") return row("yemek", "Veresiye atıştırmalık", "Borca yazıldı", { off: true });
    if (k === "rent") return row("kira", "Haftalık kira", detail.replace(/(\d+) ₺/, (_, n) => tl(n)) || "Ev kirası");
    if (k === "rent_late_paid") return row("kira", "Gecikmiş kira", "Ev kirası");
    if (k === "rent_late_fee") return row("kira", "Kira gecikme cezası", "Borca yazıldı", { off: true });
    if (k === "debt_repay") return row("borc", "Borç ödemesi", "Borcundan düştü");
    if (k === "invest_deposit") return row("yatirim", "Yatırıma aktarım", detail.replace("Toplam portföy", "Toplam yatırım").replace(/(\d+) ₺/, (_, n) => tl(n)));
    if (k === "invest_withdraw") {
      if (note.startsWith("kendi isteğiyle")) return row("yatirim", "Yatırımdan çekim", detail.replace(/(\d+) ₺/, (_, n) => tl(n)) || "Kendi isteğiyle çekti");
      return row("yatirim", "Yatırımdan çekim", "Kirayı ödemek için");
    }
    if (k === "luxury" || k === "luxury_asset") {
      const items = (Array.isArray(e.items) ? e.items : [])
        .filter((i) => i && i.name)
        .map((i) => ({ name: censorIntimate(capTr(i.name)), amount: Number(i.amount) || 0, sub: !!i.sub }));
      const fromInv = k === "luxury_asset";
      const extra = { items, off: fromInv };
      const src = fromInv ? "Yatırımdan ödendi" : "";
      if (items.length) {
        const top = items.slice().sort((a, b) => b.amount - a.amount)[0];
        const name = items.length > 1 ? `${top.name} ve ${items.length - 1} harcama daha` : top.name;
        const sub = [top.sub ? "Haftalık abonelik" : "Kişisel harcama", src].filter(Boolean).join(" · ");
        return row(top.sub ? "abonelik" : "keyif", name, sub, extra);
      }
      const generic = !detail || /^(Abonelik ve küçük|Kişisel harcama|Yatırımdan karşılanan)/.test(detail);
      return row("keyif", generic ? "Kişisel harcama" : capTr(detail), src || (generic ? "Ayrıntısı kaydedilmemiş" : "Kişisel harcama"), extra);
    }
    if (k === "gamble") return row("kumar", capTr(note.replace(/[()]/g, "").replace("kumar", "Kumar ·")), parts[0] || "");
    if (k === "pet_food") return row("evcil", capTr(note.replace(/ (yemi|maması)$/, " için $1")), "Evcil hayvan");
    if (k === "pet_vet") return row("evcil", capTr(note.replace(/ veteriner.*$/, "")) + " için veteriner", "Evcil hayvan");
    if (k === "pet_adopt") return row("evcil", after || "Evcil hayvan", "Sahiplenme");
    if (k === "out") return row("yol", "Yol masrafı", after && after !== "Dışarı" ? after : "Dışarı çıktı");
    if (k === "item_sale") return row("alisveris", after || "Eşya satışı", "Para sıkıntısı yüzünden sattı");
    if (k === "age_health") return row("saglik", "Günlük sağlık gideri", "Sağlık");
    if (k === "medicine") return row("saglik", "Eczane", "İlaç aldı");
    if (k === "counseling") return row("saglik", "Psikolojik destek", "Danışmanlık görüşmesi");
    if (k === "life_goal_purchase") return row("alisveris", after || "Hayat amacı", "Hayat amacı için aldı");
    if (k === "order") return row("alisveris", after || "Sipariş", parts.join(" · ") || "Alışveriş");
    return row("diger", looksMachine(note) ? "Hesap hareketi" : capTr(note) || "Hesap hareketi", detail);
  }

  function mapBank(log, today) {
    return (log || [])
      .map((e, i) => ({ e, i }))
      .filter(({ e }) => e && !(e.kind === "work_skipped" && !Number(e.amount)))
      .sort((a, b) =>
        String(b.e.day || "").localeCompare(String(a.e.day || "")) ||
        (Number(b.e.minute) || 0) - (Number(a.e.minute) || 0) ||
        b.i - a.i)
      .map(({ e }) => Object.assign({
        day: shortDay(e.day, today),
        date: e.day || "",
        time: e.minute != null && Number(e.minute) > 0 ? clockFromMinute(e.minute) : "",
        amount: Number(e.amount) || 0,
      }, bankRow(e)));
  }

  /* Eski harcama kayıtlarında ne alındığını başlığa taşı */
  function luxuryJournal(e, lines) {
    const mm = String(e.text || "").match(/^Küçük harcama \/ abonelik \((.+)\)$/);
    if (!mm) return null;
    const first = lines[0] || "";
    if (!first || first.startsWith("Abonelik ve küçük") || first.startsWith("Kalan bakiye"))
      return { title: `Kendine harcama yaptı (${mm[1]})`, lines: lines.filter((l) => !l.startsWith("Abonelik ve küçük")) };
    return { title: `${capTr(first)} (${mm[1]})`, lines: lines.slice(1) };
  }

  function mapHome(home, ctx) {
    const ag = home.agent || {};
    const today = ctx.todayIso || "";
    const nowMin = ctx.nowMin != null ? ctx.nowMin : 0;
    const names = ctx.names || {};
    const alive = ag.alive !== false;
    const away =
      (home.now_doing && home.now_doing.presence === "away") ||
      ag.presence === "away";
    const awayPlace =
      (home.now_doing && home.now_doing.place) || ag.away_place || null;
    const room = away
      ? placeTr(awayPlace) || "Dışarı"
      : ROOM_TR[ag.current_room] || ag.current_room || "—";
    const doing = censorIntimate(
      home.now_doing
        ? intentTr(home.now_doing.intent, home.now_doing.atoms, home.now_doing.place)
        : alive
          ? "Bekliyor"
          : "Vefat etti"
    );
    const channelNow = home.now_doing ? nowChannelLabel(home.now_doing.ai, home.now_doing.atoms) : null;

    const needs = Object.assign(
      { hunger: 0, energy: 0, hygiene: 0, bladder: 0, fun: 0, social: 0 },
      home.needs || {}
    );

    /* Olaylar yeni → eski. Sunucu life_log'u yeni→eski yollar; burada gün+dakikaya göre kesin sıralanır.
       Gün başı kararları (dakika 0) gün içinde en alta düşer. */
    const eventsDesc = (home.life_log || [])
      .filter((e) => !plannerExplanation(e.text))
      .sort(
        (a, b) =>
          String(b.day || "").localeCompare(String(a.day || "")) ||
          (Number(b.minute) || 0) - (Number(a.minute) || 0)
      );

    /* Gezinme oturumları: ayrıntı (her adım + sohbet) olaya bağlanır; eşleşmeyen oturum da listelenir */
    const surfPacks = (home.surf_packs || [])
      .slice()
      .sort((a, b) => (Number(b.start_min) || 0) - (Number(a.start_min) || 0));
    const surfUsed = new Set();
    function surfFor(e) {
      if (e.kind !== "surf") return null;
      const hit =
        surfPacks.find((p) => !p.pending && p.day === e.day && Number(p.start_min) === Number(e.minute)) ||
        surfPacks.find((p) => !p.pending && p.hud_line && p.hud_line === e.text) ||
        null;
      if (hit) surfUsed.add(hit);
      return hit;
    }
    function surfParts(p) {
      if (!p) return { lines: null, chat: null, chatWith: null };
      const chatWith = p.chat_with ? names[p.chat_with] || p.chat_with : null;
      const turns = (Array.isArray(p.chat_turns) ? p.chat_turns : [])
        .filter((t) => t && t.text)
        .map((t) => ({
          role: t.role === "self" ? "self" : "other",
          who: t.role === "self" ? ag.name || "Desp" : chatWith || "Diğer",
          text: censorIntimate(String(t.text)),
        }));
      return {
        lines: Array.isArray(p.surf_lines)
          ? p.surf_lines.filter(Boolean).map((ln) => censorIntimate(String(ln)))
          : [],
        chat: turns.length ? turns : null,
        chatWith,
      };
    }

    /* Günlük: hub episode SSOT; work+surf satırları ep.lines'ta — UI dedupe yok */
    const journal = [];
    const workBlockIds = new Set(
      eventsDesc.filter((e) => e.block_id && (e.kind === "is" || e.kind === "work")).map((e) => e.block_id)
    );
    eventsDesc.forEach((e) => {
      const rawKind = e.kind || "";
      /* Gün özeti / haftalık / yıllık: Günlük akışta değil (Gün özeti paneli + Anılar) */
      if (rawKind === "digest" || rawKind === "weekly" || rawKind === "yearly") return;
      /* Eski çift surf episode (parent work) — gizle */
      if (rawKind === "surf" && e.parent_block_id && workBlockIds.has(e.parent_block_id)) return;
      if (rawKind === "surf" && e.block_id && workBlockIds.has(e.block_id)) return;
      const kind = KIND_JOURNAL[rawKind] || "diger";
      const own = surfFor(e);
      let sp = surfParts(own);
      let pack = own;
      const inBlock = String(e.ref || "").startsWith("blk_");
      if ((rawKind === "is" || rawKind === "work" || inBlock) && !(sp.lines && sp.lines.length)) {
        const hit = surfPacks.find(
          (p) =>
            !p.pending &&
            p.day === e.day &&
            Number(p.start_min) === Number(e.minute) &&
            (rawKind === "is" || rawKind === "work" || p.in_block)
        );
        if (hit) {
          surfUsed.add(hit);
          pack = hit;
          sp = surfParts(hit);
        }
      }
      let channel = null;
      if (e.channel) channel = mapChannel(e.channel) || e.channel;
      else if (rawKind === "dm") channel = "telefon";
      else if (rawKind === "surf") channel = "bilgisayar";
      else if ((rawKind === "is" || rawKind === "work") && sp.lines && sp.lines.length) channel = "bilgisayar";
      const place = e.place
        ? ROOM_TR[e.place] || e.place
        : e.room
          ? ROOM_TR[e.room] || e.room
          : null;
      const epLines = Array.isArray(e.lines) ? e.lines.map((x) => String(x || "").trim()).filter((x) => x && !plannerExplanation(x)) : [];
      const browsing = rawKind === "surf" || !!pack || (inBlock && !!e.channel && epLines.length > 0);
      let polished;
      if (browsing) {
        const packLines = pack && Array.isArray(pack.surf_lines)
          ? pack.surf_lines.map((x) => String(x || "").trim()).filter(Boolean)
          : [];
        const hud = pack ? String(pack.hud_line || "").trim() : "";
        const written = pack ? new Set(hud ? [hud].concat(packLines) : packLines) : null;
        const cut = (ln) => ln.length >= 180 && [...written].some((w) => w.startsWith(ln));
        const kept = written ? epLines.filter((ln) => written.has(ln) || !cut(ln)) : epLines;
        const missing = packLines.filter((ln) => !kept.includes(ln));
        if (missing.length && hud && pack.in_block && !kept.includes(hud) && !packLines.includes(hud)) missing.unshift(hud);
        polished = surfJournalPayload(episodeText(e) || "Olay", kept.concat(missing), written);
      } else if (rawKind === "luxury") {
        const lx = luxuryJournal(e, epLines) || { title: episodeText(e) || "Olay", lines: epLines };
        polished = { title: censorIntimate(lx.title), lines: lx.lines.map(censorIntimate) };
      } else {
        polished = polishJournalPayload(episodeText(e) || "Olay", epLines);
      }
      let kindFinal = rawKind === "luxury" ? "alisveris" : sniffJournalKind(rawKind, polished.title) || kind;
      if (browsing && ["eglence", "sosyal", "diger"].includes(kindFinal)) kindFinal = "gezinme";
      journal.push({
        day: formatDayLabel(e.day, today),
        dayKey: String(e.day || ""),
        minute: Number(e.minute) || 0,
        t: timeLabel(e.minute),
        kind: kindFinal,
        browsing,
        title: polished.title,
        place,
        channel,
        lines: polished.lines,
        chat: sp.chat,
        chatWith: sp.chatWith,
        pending: false,
      });
    });
    surfPacks.forEach((p) => {
      if (surfUsed.has(p)) return;
      /* Work bloğuna ait paket zaten iş kartında */
      const matchedWork = eventsDesc.some(
        (e) =>
          (e.kind === "is" || e.kind === "work") &&
          e.day === p.day &&
          Number(e.minute) === Number(p.start_min)
      );
      if (matchedWork) return;
      const sp = surfParts(p.pending ? null : p);
      journal.push({
        day: formatDayLabel(p.day, today),
        dayKey: String(p.day || ""),
        minute: Number(p.start_min) || 0,
        t: timeLabel(p.start_min),
        kind: "gezinme",
        browsing: true,
        title: p.pending ? "Gezinme oturumu" : censorIntimate(p.hud_line || "") || "Gezinme oturumu",
        place: null,
        channel: "bilgisayar",
        lines: sp.lines,
        chat: sp.chat,
        chatWith: sp.chatWith,
        pending: !!p.pending,
      });
    });
    journal.sort((a, b) => b.dayKey.localeCompare(a.dayKey) || b.minute - a.minute);

    /* Az önce: bugünün olayları, en yeni üstte */
    const lifeLog = journal
      .filter((j) => !today || j.dayKey === today)
      .slice(0, 40)
      .map((j) => ({
        t: j.t,
        text: j.title,
        kind: j.kind,
        lines: j.lines,
        chat: j.chat,
        chatWith: j.chatWith,
        pending: j.pending,
      }));

    /* İhtiyaç trendi: sunucu son ~60 dk farkını verir (yoksa null) */
    const nt = home.needs_trend || null;
    const needsTrend =
      nt && nt.delta ? { windowMin: Number(nt.window_min) || 0, delta: nt.delta } : null;

    /* Şimdi: oda + ne yaptığının ayrıntısı + ne zamandır */
    const nd = home.now_doing || null;
    const doingSince = nd && nd.start_min != null ? clockFromMinute(nd.start_min) : null;
    const doingUntil = nd && nd.end_min != null ? clockFromMinute(nd.end_min) : null;
    const doingAtoms = atomsTr(nd && nd.atoms).slice(0, 2);
    const media = home.media && typeof home.media === "object" ? home.media : null;
    const rawNowAtoms = (nd && Array.isArray(nd.atoms) ? nd.atoms : []).map((a) => String(a).toLowerCase());
    const mediaParts = [];
    if (media) {
      if (media.book && (rawNowAtoms.includes("kitap") || rawNowAtoms.includes("yatakta_oku"))) {
        const pg = Number(media.book.page) || 0;
        const tot = Number(media.book.total_pages) || 0;
        mediaParts.push(tot ? `${media.book.title} (${pg}/${tot} s.)` : media.book.title);
      }
      if (media.series && rawNowAtoms.includes("dizi")) {
        const ep = Number(media.series.episode) || 0;
        const tot = Number(media.series.total_episodes) || 0;
        mediaParts.push(tot ? `${media.series.title} (${ep}/${tot}. bölüm)` : media.series.title);
      }
      if (media.music && (rawNowAtoms.includes("muzik") || rawNowAtoms.includes("yatakta_muzik"))) {
        const mTxt = [media.music.artist, media.music.title].filter(Boolean).join(" — ");
        if (mTxt) mediaParts.push(mTxt);
      }
    }
    const ndNote = nd && nd.note && !plannerExplanation(nd.note) ? String(nd.note).trim() : "";
    const doingDetail = mediaParts.length
      ? (ndNote ? `${mediaParts.join(" · ")} — ${ndNote}` : mediaParts.join(" · "))
      : ndNote || (nd && doingAtoms.length ? doingAtoms.join(", ") : "");

    const career = mapCareer(home.career, ag);
    if (career && home.last_work && typeof home.last_work === "object") {
      const lw = home.last_work;
      career.lastWork = {
        day: lw.day || "",
        hours: Number(lw.hours) || 0,
        perf: Number(lw.perf_pct) || 0,
        pay: Number(lw.earned_net) || 0,
        title: lw.tier_title || "",
        dayLabel: shortDay(lw.day, today),
        duration: hoursText(lw.hours),
      };
    }
    if (career && home.employment) {
      career.employment = home.employment;
      career.skill = home.career?.skill_name || "";
      career.ladder = home.employment.ladder || [];
      career.next = career.ladder[career.level]?.xp || 0;
      if (career.status === "employed") career.xp = Math.floor(Number(home.career.xp) || 0);
    } else if (career && career.status === "employed") {
      /* career_model: TIER_PAY, XP_THRESHOLDS, SHIFT_MULT */
      const mult = { "gündüz": 1, gece: 1.15, esnek: 0.95 }[career.shift] || 1;
      const thr = [0, 60, 180, 400, 800];
      career.ladder = [400, 500, 625, 750, 900].map((p, i) => ({
        name: career.tiers[i] || `${i + 1}. kademe`,
        pay: Math.round(p * mult),
        xp: thr[i],
      }));
      career.skill = (home.career && home.career.skill_name) || "";
      career.lowDays = Number(home.career && home.career.low_perf_days) || 0;
    }

    const goalRaw = home.life_goal;
    const goalPending =
      !goalRaw ||
      goalRaw.status === "pending" ||
      (!goalRaw.title && !goalRaw.label);
    const lifeGoal = goalPending
      ? null
      : {
          label: goalRaw.title || goalRaw.label || "—",
          why: goalRaw.why || "",
          milestones: Array.isArray(goalRaw.milestones) ? goalRaw.milestones : [],
          milestoneDone: Array.isArray(goalRaw.milestone_done) ? goalRaw.milestone_done : [],
          progress: Math.round(
            (Number(goalRaw.progress) <= 1
              ? Number(goalRaw.progress) * 100
              : Number(goalRaw.progress)) || 0
          ),
          view: goalView(goalRaw, ag, career, home.bonds, names),
        };

    const savingsGoal = mapSavingsGoal(home.savings_goal);

    const economy = (home.economy_log || [])
      .slice()
      .reverse()
      .map((e) => {
        let time = e.time || "";
        if (!time && e.minute != null) time = clockFromMinute(e.minute);
        const rawNote = String(e.note || e.kind || "Hareket");
        const amtNum = Number(e.amount) || 0;
        let title = rawNote;
        if (rawNote === "otomatik lüks/abonelik") {
          title = "Abonelik ve küçük harcamalar";
        } else if (e.kind === "gamble" && amtNum === 0) {
          title = `${rawNote.charAt(0).toUpperCase()}${rawNote.slice(1)} · başa baş`;
        } else if (rawNote.startsWith("sipariş:")) {
          title = "Sipariş:" + rawNote.slice("sipariş:".length);
        }
        return {
          day: formatDayLabel(e.day, today),
          date: e.day || "",
          time,
          amount: amtNum,
          title,
          detail: e.detail ? String(e.detail) : "",
          kind: KIND_ECO[e.kind] || "diger",
        };
      });

    const PLACEMENT_TR = { oda: "Oda", dolap: "Dolap" };
    function orderPlace(o) {
      const spot = o.place || o.delivery_spot;
      return ROOM_TR[spot] || spot || "—";
    }
    /* Siparişler: yolda + kapıda (teslim alınmayı bekliyor); teslim/kullanıldı → envanter */
    const ORDER_STATUS_TR = { yolda: "yolda", kapida: "kapıda bekliyor", sipariş: "yolda", siparis: "yolda" };
    const orders = (home.orders || [])
      .filter((o) => o && (o.status === "yolda" || o.status === "kapida" || o.status === "sipariş" || o.status === "siparis"))
      .map((o) => ({
        item: o.item || o.name || "Sipariş",
        status: ORDER_STATUS_TR[o.status] || o.status || "yolda",
        place: orderPlace(o),
        when: o.day ? formatDayLabel(o.day, today) : o.when || "",
        price: Number(o.price) || 0,
        shop: o.shop || "",
        food: String(o.kind || "") === "food",
      }));

    const inventory = (home.orders || [])
      .filter((o) => {
        if (!o) return false;
        const food = String(o.kind || "") === "food" || String(o.id || "").startsWith("food-");
        if (food) return false;
        return o.status === "teslim" || o.status === "kullanıldı" || o.status === "satıldı";
      })
      .map((o) => {
        const sinceIso =
          o.status === "satıldı"
            ? o.sold_day || o.used_day || o.delivered_day || o.day
            : o.delivered_day || o.day;
        return {
          item: o.item || o.name || "Eşya",
          place: PLACEMENT_TR[o.placement] || orderPlace(o),
          since: sinceIso ? formatDayLabel(sinceIso, today) : "",
          status: o.status,
          price: Number(o.price) || 0,
        };
      });

    const mediaView = media
      ? {
          book:
            media.book && media.book.title
              ? {
                  title: media.book.title,
                  author: media.book.author || "",
                  genre: media.book.genre || "",
                  page: Number(media.book.page) || 0,
                  totalPages: Number(media.book.total_pages) || 0,
                  started: media.book.started_day
                    ? formatDayLabel(media.book.started_day, today)
                    : "",
                }
              : null,
          series:
            media.series && media.series.title
              ? {
                  title: media.series.title,
                  genre: media.series.genre || "",
                  episode: Number(media.series.episode) || 0,
                  totalEpisodes: Number(media.series.total_episodes) || 0,
                  started: media.series.started_day
                    ? formatDayLabel(media.series.started_day, today)
                    : "",
                }
              : null,
          music:
            media.music && media.music.title
              ? {
                  title: media.music.title,
                  artist: media.music.artist || "",
                  genre: media.music.genre || "",
                  day: media.music.day ? formatDayLabel(media.music.day, today) : "",
                }
              : null,
          finishedBooks: (media.finished_books || []).slice(-5).reverse().map((fb) => ({
            title: fb.title || "",
            author: fb.author || "",
            day: fb.finished_day ? formatDayLabel(fb.finished_day, today) : "",
          })),
          finishedSeries: (media.finished_series || []).slice(-5).reverse().map((fs) => ({
            title: fs.title || "",
            day: fs.finished_day ? formatDayLabel(fs.finished_day, today) : "",
          })),
        }
      : null;

    const bonds = (home.bonds || []).map((b) => ({
      peer: b.peer_name || names[b.peer] || b.peer,
      stage: STAGE_TR[b.stage] || b.stage || "yabancı",
      bond: Number(b.bond) || 0,
      title: b.relationship_title ? censorIntimate(b.relationship_title) : null,
      conflict: !!b.conflict,
      stageKey: b.stage || "",
      lastContact: b.last_contact_day ? shortDay(b.last_contact_day, today) : "",
      note: b.note ? censorIntimate(String(b.note).replace(/\s*\[not:[^\]]*\]\s*$/u, "").trim()) || null : null,
      topics: (Array.isArray(b.open_loops)
        ? b.open_loops
        : Array.isArray(b.open_topics)
          ? b.open_topics
          : Array.isArray(b.topics)
            ? b.topics
            : []).map((t) => (t && typeof t === "object" ? { ...t, topic: censorIntimate(t.topic) } : censorIntimate(t))),
    }));

    /* Anılar: yalnız damıtılmış kayıtlar (günlük olaylar Günlük'te) */
    const memories = (home.memory_timeline || [])
      .map((m) => {
        if (m.kind === "yearly") {
          return {
            kind: "yearly",
            day: formatDayLabel(m.day, today) + (m.age != null ? " · " + m.age + ". yaş" : ""),
            label: "Yıllık bölüm",
            title: censorIntimate(m.title || ""),
            text: censorIntimate(m.text || ""),
          };
        }
        if (m.kind === "weekly") {
          return {
            kind: "weekly",
            day: formatDayLabel(m.day, today),
            label: "Haftalık özet",
            title: "",
            text: censorIntimate(m.text || ""),
          };
        }
        if (m.kind === "reflection") {
          return {
            kind: "reflection",
            day: formatDayLabel(m.day, today),
            label: "Yansıma",
            title: "",
            text: censorIntimate(m.text || ""),
          };
        }
        if (m.kind === "milestone") {
          return {
            kind: "milestone",
            day: formatDayLabel(m.day, today),
            label: "Dönüm noktası",
            title: "",
            text: episodeText({ kind: m.source_kind, ref: m.ref, text: m.text }) || "—",
            source: m.source_kind || "",
          };
        }
        return null;
      })
      .filter(Boolean);

    const wall = (home.wall_posts || []).map((w) => ({
      who: w.author_name || w.who || names[w.author_id] || ag.name || "—",
      text: wallText(w),
      ago: formatDayLabel(w.day, today),
    }));

    const pet = mapPet(home.pet);

    const gam = home.gambling_stats || {};
    const memorial = home.memorial
      ? {
          cause: home.memorial.cause || home.memorial.death_cause || ag.death_cause,
          room:
            ROOM_TR[home.memorial.room || home.memorial.death_room || ag.death_room] ||
            home.memorial.room ||
            home.memorial.death_room ||
            ag.death_room ||
            "—",
          date: formatDayLabel(
            home.memorial.day || home.memorial.death_day || home.memorial.date,
            today
          ),
          text: censorIntimate(
            home.memorial.text ||
              home.memorial.body ||
              home.memorial.death_note ||
              ""
          ),
        }
      : !alive && ag.death_cause
        ? {
            cause: ag.death_cause,
            room: ROOM_TR[ag.death_room] || ag.death_room || "—",
            date: formatDayLabel(ag.death_day, today),
            text: censorIntimate(ag.death_note || ""),
          }
        : null;

    let discovery = null;
    const disc = home.discovery;
    if (Array.isArray(disc) && disc.length) {
      const last = disc[disc.length - 1];
      const ids = last.suggestions || [];
      const labels = ids.map((id) => names[id] || id).filter(Boolean);
      discovery = {
        text: labels.length ? "Keşif: " + labels.join(", ") : null,
        status: labels.length ? "hazir" : "bekliyor",
      };
    } else if (disc && typeof disc === "object") {
      discovery = {
        text: disc.text || null,
        status: disc.status === "pending" || !disc.text ? "bekliyor" : "hazir",
      };
    }

    const depStage = DEP_TR[ag.depression_stage] || ag.depression_stage || "yok";

    return {
      id: ag.agent_id,
      name: ag.name || "Desp",
      alive,
      pending: false,
      bio: home.portrait || home.blurb || null,
      archetype: archetypeTr(home.archetype),
      descriptors: mapDescriptors(home.descriptors),
      identityParagraphs: mapIdentityParagraphs(home.identity_paragraphs),
      identitySpectrum: mapIdentitySpectrum(home.identity_spectrum),
      passions: mapPassions(home.passions),
      passionLabels: mapPassions(home.passions).map((p) => PASSION_TR[p.toLowerCase()] || capTr(p)),
      portrait: home.portrait ? censorIntimate(String(home.portrait)) : "",
      values: Array.isArray(home.values_text) ? home.values_text.map((v) => capTr(v)).filter(Boolean) : [],
      axes: home.axes && typeof home.axes === "object" ? home.axes : null,
      punchLine: mapPunchLine(
        home.punch_line,
        home.descriptors,
        home.identity_paragraphs
      ),
      gameClock: clockFromMinute(nowMin),
      day: formatDayLabel(today, today),
      money: Number(ag.money) || 0,
      debt: Number(ag.debt) || 0,
      invested: Number(ag.invested) || 0,
      rentDue: Number(ag.rent_due_in_days) || 0,
      rentAmount: Number(ag.rent_amount) || 0,
      rentOverdue: Number(ag.rent_overdue_days) || 0,
      room,
      doing,
      channelNow,
      health: Number(ag.health) || 0,
      mood: Number(ag.mood) || 0,
      depression: Number(ag.depression) || 0,
      depressionStage: depStage === "yok" ? "yok" : depStage,
      vitality: Number(ag.vitality) || 0,
      illness: Number(ag.illness) || 0,
      age: ag.age != null ? ag.age : null,
      lifeStage: ag.retired ? "Emekli" : lifeStageTr(ag.life_stage),
      retired: !!ag.retired,
      lifeSatisfaction:
        ag.life_satisfaction != null ? Number(ag.life_satisfaction) : null,
      deviceOnline: !!ag.device_online,
      career,
      lifeGoal,
      goalRest: home.goal_rest ? { why: censorIntimate(home.goal_rest.why || "") } : null,
      needs,
      needWatch: home.need_watch || { bad: 35, warn: 50 },
      sleep: mapSleep(home.sleep),
      gambling: {
        sessions: Number(gam.sessions) || 0,
        net: Number(gam.net) || 0,
      },
      savingsGoal,
      alerts: mapAlerts(home.alerts),
      thoughts: mapThoughts(home.thoughts),
      digest: home.digest ? censorIntimate(home.digest) : null,
      digestDay: home.digest_day ? formatDayLabel(home.digest_day, today) : null,
      lifeLog,
      journal,
      needsTrend,
      doingDetail,
      doingSince,
      doingUntil,
      dms: ctx.dms || [],
      stories: ctx.stories || [],
      feed: ctx.feed || [],
      wall,
      bonds,
      world: ctx.worldEvents || [],
      weeklyEvent: ctx.weeklyEvent || null,
      dailyBulletin: ctx.dailyBulletin || null,
      recentNews: ctx.recentNews || [],
      calendar: ctx.calendar || { season: "—", weekend: false, holiday: null },
      market: ctx.market || { regime: "—", inflation: "" },
      orders,
      inventory,
      foodStock: Array.isArray(home.food_stock) ? home.food_stock : [],
      neighbors: Array.isArray(home.neighbors)
        ? home.neighbors.map((nb) =>
            nb && typeof nb === "object"
              ? Object.assign({}, nb, { room: ROOM_TR[nb.room] || nb.room || null })
              : nb
          )
        : [],
      todayIso: today || null,
      media: mediaView,
      economy,
      bank: mapBank(home.economy_log, today),
      subscriptions: ((media && media.subscriptions) || [])
        .filter((s) => s && s.name && s.paid_day)
        .map((s) => ({ name: censorIntimate(capTr(s.name)), price: Number(s.price) || 0, paid: shortDay(s.paid_day, today) })),
      pet,
      pastPets: mapPastPets(home.past_pets, today),
      completedGoals: mapCompletedGoals(home.completed_goals, today),
      memories,
      traits: mapTraits(home.traits),
      discovery,
      memorial,
    };
  }

  /* Ortak akış kartı (K8) — web SSOT. Ham /api/feed değil; UI yalnız bu şekli çizer.
     {
       who, caption, ago, hue, image_url,
       likes: number,
       liked_by: string[],          // görünen adlar (sıra korunur)
       likes_label: string,         // "Mira beğendi" / "Mira ve Ege beğendi" / …
       comments: number,
       comment_preview: {who,text}[]  // salt okunur yorum satırları (tavanlı)
     }
  */
  const FEED_COMMENT_PREVIEW_MAX = 12;

  function agentDisplayName(agentId, names, fallback) {
    if (!agentId) return fallback || "Birisi";
    return (names && names[agentId]) || fallback || agentId || "Birisi";
  }

  function formatLikesLabel(likedBy, likeCount) {
    const named = (Array.isArray(likedBy) ? likedBy : []).filter(Boolean);
    const n = Math.max(Number(likeCount) || 0, named.length);
    if (n <= 0) return "";
    if (!named.length) return n === 1 ? "1 kişi beğendi" : `${n} kişi beğendi`;
    if (named.length === 1) return `${named[0]} beğendi`;
    if (named.length === 2) return `${named[0]} ve ${named[1]} beğendi`;
    if (named.length === 3 && n <= 3) {
      return `${named[0]}, ${named[1]} ve ${named[2]} beğendi`;
    }
    return `${named[0]}, ${named[1]} ve ${n - 2} kişi beğendi`;
  }

  function mapFeed(posts, names, todayIso, nowMin) {
    const nameMap = names || {};
    return (posts || []).map((p) => {
      const who = p.author_name || agentDisplayName(p.author_id, nameMap);
      const likeRows = Array.isArray(p.likes) ? p.likes : [];
      const liked_by = likeRows
        .map((row) => {
          if (typeof row === "string") return agentDisplayName(row, nameMap);
          const id = row && row.agent_id;
          return id ? agentDisplayName(id, nameMap) : null;
        })
        .filter(Boolean);
      const likes =
        liked_by.length ||
        (typeof p.likes === "number" ? p.likes : 0) ||
        0;
      const commentRows = Array.isArray(p.comments) ? p.comments : [];
      const comments =
        commentRows.length ||
        (typeof p.comments === "number" ? p.comments : 0) ||
        0;
      const comment_preview = commentRows
        .slice(0, FEED_COMMENT_PREVIEW_MAX)
        .map((c) => ({
          who:
            (c && c.author_name) ||
            agentDisplayName(c && c.author_id, nameMap),
          text: censorIntimate((c && c.text) || ""),
        }))
        .filter((c) => c.text);
      return {
        who,
        caption: censorIntimate(p.caption || ""),
        ago: agoFrom(p.day, p.minute, todayIso, nowMin),
        likes,
        liked_by,
        likes_label: formatLikesLabel(liked_by, likes),
        comments,
        hue: hueOf(who),
        image_url: p.image_url || null,
        comment_preview,
      };
    });
  }

  function mapThreads(threads, meId, names, todayIso) {
    return (threads || []).map((th) => {
      const pair = th.pair || [];
      const peerId = pair.find((id) => id !== meId) || pair[0];
      const peer = names[peerId] || peerId || "—";
      const msgs = th.messages || [];
      const last = msgs[msgs.length - 1];
      const unread = msgs.some(
        (m) => m.to === meId && !m.read && m.author !== meId
      );
      const lastDay = last && last.day ? formatDayLabel(last.day, todayIso) : "";
      const lastClock = last && last.minute != null ? clockFromMinute(last.minute) : "";
      return {
        peer,
        unread: !!unread,
        channel: mapChannel(last && last.channel) || "telefon",
        when: [lastDay && lastDay !== "Bugün" ? lastDay : "", lastClock || lastDay]
          .filter(Boolean)
          .join(" · "),
        thread: msgs.map((m) => ({
          who: names[m.author] || m.author,
          text: censorIntimate(m.text || ""),
          t: clockFromMinute(m.minute),
          day: m.day ? formatDayLabel(m.day, todayIso) : "",
          dayKey: m.day || "",
          image_url:
            (m.attachment && m.attachment.status === "ok" && m.attachment.url) ||
            m.image_url ||
            null,
        })),
      };
    });
  }

  function chipsFromEffects(fx) {
    if (!fx || typeof fx !== "object") return [];
    const chips = [];
    const th = fx.thought;
    if (Array.isArray(th) && th.length >= 3 && Number(th[2]) !== 0) {
      chips.push(Number(th[2]) > 0 ? "Moral +" : "Moral −");
    }
    if (Number(fx.social_bias) >= 0.02) chips.push("Sosyal hava");
    if (Number(fx.rest_bias) >= 0.02) chips.push("Evde kalma");
    if (Number(fx.spend_bias) >= 0.02) chips.push("Harcama isteği");
    if (Number(fx.work_bias) <= -0.02) chips.push("İş yavaş");
    else if (Number(fx.work_bias) >= 0.02) chips.push("İş temposu");
    if (fx.inflation_shock) chips.push("Fiyatlar sert");
    if (fx.market_force === "bull") chips.push("Piyasa yükseliş");
    if (fx.market_force === "bear") chips.push("Piyasa düşüş");
    if (fx.outage_days) chips.push("Bağlantı zor");
    return chips.slice(0, 4);
  }

  function liveWorldChips(chips, world) {
    let out = (chips || []).filter(Boolean);
    if (world && !world.inflation_shock) out = out.filter((c) => c !== "Fiyatlar sert");
    if (world && !world.outage) out = out.filter((c) => c !== "Bağlantı zor");
    return out.slice(0, 4);
  }

  function mapWorldSlot(ev, world) {
    if (!ev || typeof ev !== "object") return null;
    const pending = !!ev.news_pending || !(ev.headline || ev.body);
    const chips = Array.isArray(ev.chips)
      ? ev.chips
      : chipsFromEffects(ev.effects);
    return {
      tier: ev.tier || "",
      day: ev.day || "",
      headline: pending ? "" : censorIntimate(ev.headline || ""),
      body: pending ? "" : censorIntimate(ev.body || ""),
      pending,
      chips: liveWorldChips(chips, world),
    };
  }

  function mapWorld(world) {
    const cal = world.calendar || {};
    const news = world.news || [];
    const market = world.market || {};
    const events = [];
    const wx = world.weather || cal.weather;
    if (wx && (wx.label || wx.condition)) {
      events.push({
        kind: "hava",
        text: wx.label || `${wx.condition} · ${wx.temp_c}°C`,
        condition: wx.condition || "",
        temp: wx.temp_c != null ? Number(wx.temp_c) : null,
      });
    }
    const weekly = mapWorldSlot(world.weekly_event || world.active_event, world);
    const daily = mapWorldSlot(world.daily_bulletin, world);
    news.forEach((n) => {
      if (typeof n === "string") {
        if (n.trim()) events.push({ kind: "haber", text: n });
        return;
      }
      if (n.tier === "weekly" || n.tier === "daily") return; /* hero/gazete ayrı */
      const text =
        n.headline || n.title || n.text || n.body
          ? [n.headline || n.title || "", n.body || n.text || ""]
              .filter(Boolean)
              .join(" — ")
          : "";
      if (text) events.push({ kind: "haber", text, day: n.day || "" });
    });
    /* Son günler: kartlarda duran bugünün gazetesi ve bu haftanın olayı tekrarlanmaz */
    const heroHeads = new Set(
      [weekly && weekly.headline, daily && daily.headline]
        .map((h) => String(h || "").trim().toLocaleLowerCase("tr-TR"))
        .filter(Boolean)
    );
    const recent = (news || [])
      .filter((n) => n && typeof n === "object" && (n.headline || n.body || n.news_pending))
      .filter((n) => !heroHeads.has(String(n.headline || "").trim().toLocaleLowerCase("tr-TR")))
      .slice(-7)
      .reverse()
      .map((n) => ({
        kind: n.tier === "weekly" ? "haftalik" : "haber",
        text: n.news_pending && !(n.headline || n.body)
          ? "Bekliyor"
          : [n.headline || "", n.body || ""].filter(Boolean).join(" — "),
        day: n.day || "",
        dayLabel: shortDay(n.day, world.day),
        headline: censorIntimate(n.headline || ""),
        body: censorIntimate(n.body || ""),
        chips: n.chips || [],
      }));
    if (world.outage) {
      events.push({ kind: "haber", text: "Şebeke kesintisi" });
    }
    const regimeMap = {
      bull: "yükseliş",
      bear: "düşüş",
      flat: "durağan",
      sideways: "durağan",
    };
    const regime =
      regimeMap[market.regime] || market.regime || "—";
    const infl =
      world.inflation_shock != null && Number(world.inflation_shock) !== 0
        ? "şok +" + world.inflation_shock
        : market.last_pct != null
          ? (Number(market.last_pct) * 100).toFixed(2) + "%"
          : "";
    return {
      worldEvents: events,
      recentNews: recent,
      weeklyEvent: weekly,
      dailyBulletin: daily,
      calendar: {
        season: cal.season || "—",
        weekend: !!cal.weekend,
        holiday: cal.holiday || null,
      },
      market: {
        regime,
        inflation: infl,
        change: market.last_pct != null ? Number(market.last_pct) * 100 : null,
        priceRise: Number(world.inflation_shock) > 0 ? Number(world.inflation_shock) * 100 : 0,
      },
    };
  }

  function mapCast(agents, memorials) {
    const memBy = {};
    (memorials || []).forEach((m) => {
      if (m.agent_id) memBy[m.agent_id] = m;
    });
    return (agents || []).map((a) => {
      const row = {
        id: a.agent_id,
        name: a.name,
        hue: hueOf(a.name),
        alive: a.alive !== false,
      };
      if (!row.alive) {
        const m = memBy[a.agent_id];
        row.memorial = m
          ? {
              cause: m.cause || m.death_cause || a.death_cause,
              room:
                ROOM_TR[m.room || m.death_room || a.death_room] ||
                m.room ||
                m.death_room ||
                a.death_room ||
                "—",
              date: (m.day || m.death_day || m.date)
                ? formatDayLabel(m.day || m.death_day || m.date)
                : "",
              text: m.text || m.body || m.death_note || "",
            }
          : {
              cause: a.death_cause || "physical_neglect",
              room: ROOM_TR[a.death_room] || a.death_room || "—",
              date: "",
              text: "",
            };
      }
      return row;
    });
  }

  /* Kabuk (bekleyen / vefat): bundle'dan ortak feed·dünya·takvim·piyasa alır.
     shared yok / eksik → boş ama tanımlı değerler (undefined yok). */
  function sharedParts(shared, cast) {
    const s = shared && typeof shared === "object" ? shared : {};
    const feed = Array.isArray(s.feed) ? s.feed : [];
    const world = Array.isArray(s.worldEvents)
      ? s.worldEvents
      : Array.isArray(s.world)
        ? s.world
        : [];
    const calendar =
      s.calendar && typeof s.calendar === "object"
        ? s.calendar
        : { season: "—", weekend: false, holiday: null };
    const market =
      s.market && typeof s.market === "object"
        ? s.market
        : { regime: "—", inflation: "" };
    const todayIso = s.todayIso || "";
    const nowMin = s.nowMin != null ? s.nowMin : null;
    const name = (cast && cast.name) || "";
    return {
      feed,
      world,
      weeklyEvent: s.weeklyEvent || null,
      dailyBulletin: s.dailyBulletin || null,
      recentNews: Array.isArray(s.recentNews) ? s.recentNews : [],
      calendar,
      market,
      stories: mapStoriesFromFeed(feed, name),
      gameClock: nowMin != null ? clockFromMinute(nowMin) : "—",
      day: todayIso ? formatDayLabel(todayIso, todayIso) : "",
    };
  }

  function shellBase(cast, shared) {
    const c = cast || {};
    const sp = sharedParts(shared, c);
    return {
      id: c.id,
      name: c.name || "Desp",
      alive: true,
      pending: false,
      bio: null,
      archetype: null,
      descriptors: [],
      identityParagraphs: [],
      identitySpectrum: [],
      passions: [],
      punchLine: null,
      gameClock: sp.gameClock,
      day: sp.day,
      money: null,
      debt: 0,
      invested: 0,
      rentDue: 0,
      rentAmount: 0,
      rentOverdue: 0,
      room: "—",
      doing: "Bekliyor",
      channelNow: null,
      health: null,
      mood: null,
      depression: 0,
      depressionStage: "yok",
      vitality: null,
      illness: 0,
      age: null,
      lifeStage: null,
      retired: false,
      lifeSatisfaction: null,
      deviceOnline: false,
      career: null,
      lifeGoal: null,
      needs: {},
      sleep: null,
      gambling: null,
      savingsGoal: null,
      alerts: [],
      thoughts: [],
      digest: null,
      digestDay: null,
      lifeLog: [],
      journal: [],
      surf: [],
      dms: [],
      stories: sp.stories,
      feed: sp.feed,
      wall: [],
      bonds: [],
      world: sp.world,
      weeklyEvent: sp.weeklyEvent,
      dailyBulletin: sp.dailyBulletin,
      recentNews: sp.recentNews,
      calendar: sp.calendar,
      market: sp.market,
      orders: [],
      inventory: [],
      economy: [],
      pet: null,
      pastPets: [],
      completedGoals: [],
      memories: [],
      traits: [],
      discovery: { text: null, status: "bekliyor" },
      memorial: null,
    };
  }

  window.DESP_pendingShell = function DESP_pendingShell(cast, shared) {
    return Object.assign(shellBase(cast, shared), {
      alive: true,
      pending: true,
    });
  };

  window.DESP_deadShell = function DESP_deadShell(cast, shared) {
    const c = cast || {};
    const mem = c.memorial || null;
    return Object.assign(shellBase(c, shared), {
      alive: false,
      pending: false,
      day: (mem && mem.date) || shellBase(c, shared).day,
      money: 0,
      room: (mem && mem.room) || "—",
      doing: "Vefat etti",
      health: 0,
      mood: 0,
      vitality: 0,
      alerts: [{ level: "kotu", text: "Vefat etti" }],
      discovery: null,
      memorial: mem,
    });
  };

  async function loadBundle(preferredId) {
    const [health, agentsBody, worldBody, feedBody, memorialsBody] =
      await Promise.all([
        fetchJson("/api/health"),
        fetchJson("/api/agents"),
        fetchJson("/api/world"),
        fetchJson("/api/feed?limit=40"),
        fetchJson("/api/memorials"),
      ]);
    const allAgents = (agentsBody.agents || []).filter((a) => a.life_started !== false);
    const names = {};
    allAgents.forEach((a) => {
      names[a.agent_id] = a.name;
    });
    /* İzleyici: seçicide yalnız kendi Desp'i; diğerleri yalnız isim sözlüğünde */
    const viewing = !hubToken() && !!viewerToken();
    const self = allAgents.find((a) => a.self);
    if (viewing && !self) {
      const err = new Error(MSG_VIEW_401);
      err.status = 401;
      err.badView = true;
      throw err;
    }
    const agents = viewing ? [self] : allAgents;
    const cast = mapCast(agents, memorialsBody.memorials || []);
    const todayIso = health.game_day || worldBody.day || "";
    const nowMin = health.game_minute != null ? health.game_minute : 0;
    const w = mapWorld(worldBody);
    const feed = mapFeed(feedBody.posts || [], names, todayIso, nowMin);

    let primaryId = viewing ? self.agent_id : preferredId;
    if (viewing && self.alive === false) {
      const shared = {
        cast, names, todayIso, nowMin, feed,
        worldEvents: w.worldEvents,
        weeklyEvent: w.weeklyEvent,
        dailyBulletin: w.dailyBulletin,
        recentNews: w.recentNews,
        calendar: w.calendar,
        market: w.market,
      };
      return Object.assign(shared, {
        primaryId,
        primary: window.DESP_deadShell(cast[0], shared),
      });
    }
    /* Ölü desp için /api/home çağrılmaz; canlı olan birincil seçilir */
    if (!primaryId || !agents.some((a) => a.agent_id === primaryId && a.alive !== false)) {
      const alive = agents.find((a) => a.alive);
      primaryId = (alive || agents[0] || {}).agent_id;
    }
    if (!primaryId) throw new Error("Henüz isim almış Desp yok");

    const home = await fetchJson("/api/home?agent=" + encodeURIComponent(primaryId));
    let threadsBody = { threads: [] };
    try {
      threadsBody = await fetchJson(
        "/api/threads?agent=" + encodeURIComponent(primaryId)
      );
    } catch (_) {}
    const dms = mapThreads(threadsBody.threads || [], primaryId, names, todayIso);

    const meName = (home.agent && home.agent.name) || names[primaryId] || "";
    const stories = mapStoriesFromFeed(feed, meName);
    const primary = mapHome(home, {
      todayIso,
      nowMin,
      names,
      dms,
      feed,
      stories,
      worldEvents: w.worldEvents,
      weeklyEvent: w.weeklyEvent,
      dailyBulletin: w.dailyBulletin,
      recentNews: w.recentNews,
      calendar: w.calendar,
      market: w.market,
    });

    return {
      cast,
      primary,
      primaryId,
      names,
      todayIso,
      nowMin,
      feed,
      worldEvents: w.worldEvents,
      weeklyEvent: w.weeklyEvent,
      dailyBulletin: w.dailyBulletin,
      recentNews: w.recentNews,
      calendar: w.calendar,
      market: w.market,
    };
  }

  async function reloadAgent(agentId, shared) {
    const castRow = (shared.cast || []).find((c) => c.id === agentId);
    if (castRow && !castRow.alive) {
      return window.DESP_deadShell(castRow, shared);
    }
    const home = await fetchJson("/api/home?agent=" + encodeURIComponent(agentId));
    let threadsBody = { threads: [] };
    try {
      threadsBody = await fetchJson(
        "/api/threads?agent=" + encodeURIComponent(agentId)
      );
    } catch (_) {}
    const dms = mapThreads(
      threadsBody.threads || [],
      agentId,
      shared.names || {},
      shared.todayIso
    );
    const meName =
      (home.agent && home.agent.name) ||
      (shared.names || {})[agentId] ||
      "";
    const feed = shared.feed || [];
    const stories = mapStoriesFromFeed(feed, meName);
    return mapHome(home, {
      todayIso: shared.todayIso,
      nowMin: shared.nowMin,
      names: shared.names || {},
      dms,
      feed,
      stories,
      worldEvents: shared.worldEvents || [],
      weeklyEvent: shared.weeklyEvent || null,
      dailyBulletin: shared.dailyBulletin || null,
      recentNews: shared.recentNews || [],
      calendar: shared.calendar || {},
      market: shared.market || {},
    });
  }

  window.DESP_API = {
    fetchJson,
    hubToken,
    viewerToken,
    forgetViewer,
    claimRequest,
    withToken,
    loadBundle,
    reloadAgent,
    mapHome,
    mapCast,
    mapFeed,
    formatLikesLabel,
    mapStoriesFromFeed,
    mapThreads,
    mapWorld,
    hueOf,
    archetypeTr,
    mapPunchLine,
    censorIntimate,
    lifeStageTr,
    intentTr,
    atomsTr,
    thoughtTr,
    mapThoughts,
    mapSavingsGoal,
    mapPet,
    mapCareer,
    refLabel,
    episodeText,
    wallText,
  };
})();
