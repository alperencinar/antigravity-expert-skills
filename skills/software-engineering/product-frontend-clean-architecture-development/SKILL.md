---
name: product-frontend-clean-architecture-development
description: Use this skill as the master frontend architecture orchestrator to guide, design, and refactor React, Next.js (server-rendered or static export / Capacitor), React Native, and Expo applications according to Clean Architecture principles, Feature-Sliced Design, and strict separation of presentation, domain, and infrastructure layers.
category: development
triggers:
- develop frontend screen
- write clean architecture component
- refactor page to modular structure
- create frontend module
- implement clean view
- audit frontend architecture
user-invocable: true
---
# Master Frontend Clean Architecture Orchestrator

Bu skill; modern web, mobil (React Native / Expo) ve çapraz platform frontend projelerinde **Clean Architecture (Temiz Mimari)** ve **Feature-Sliced Design (FSD)** standartlarını uçtan uca koordine eden ana orkestratördür.

Projeyi 3 temel mimari katmana ve 6 alt uzmanlık alanına bölerek monolitik bileşenleri engeller, iş mantığını saf tutar ve yüksek performanslı, test edilebilir sistemler inşa eder.

Master Araştırma Raporu: [senior_frontend_architecture_and_competencies_master_report.md](researches/senior_frontend_architecture_and_competencies_master_report.md)

---

## 🧭 0. Uygulanabilirlik: Platform ve Render Profili (Önce Bunu Belirle)

Kod yazmadan önce projenin profilini tespit et; kurallar profile göre uygulanır. **Projenin kendi kuralları (`CLAUDE.md`, `AGENTS.md`, kural dosyaları, lint ayarı) bu skill ile çelişirse proje kuralı geçerlidir**; çelişkiyi sessizce çözme, raporla.

| Profil | Nasıl anlaşılır | Bu profilde GEÇERSİZ kurallar | Yerine |
|---|---|---|---|
| **A. Sunuculu web** (Next.js SSR / RSC, BFF) | `output: 'export'` yok; `middleware`, route handler veya Server Action var | React Native / Expo maddeleri | — |
| **B. Statik web / SPA / Capacitor** | `output: 'export'`, Vite SPA veya Capacitor WebView; çalışan bir Node sunucusu yok | BFF + `HttpOnly` çerez zorunluluğu, `middleware` ile nonce CSP, `server-only` / Taint API, Server Action, React Native / Expo maddeleri | Oturumu istemci SDK'sı yönetir; asıl güvenlik sınırı sunucudaki yetkilendirmedir (ör. RLS + RPC). CSP, barındırma başlıkları veya `<meta http-equiv>` ile **hash tabanlı** verilir. Ayrıntı: Infrastructure §6 ve Quality §5. |
| **C. React Native / Expo** | `expo` / `react-native` bağımlılığı var | CSP, DOM, `nuqs` ve web `localStorage` maddeleri | Skill içindeki React Native / Expo maddeleri |

* Profilde veya projede olmayan bir bağımlılığı (ör. statik projeye BFF, web projesine FlashList, kurulu olmayan bir durum/test kütüphanesi) kullanıcıya sormadan ekleme.
* Kontrol listelerinde yalnızca projenin profiline ait maddeler işaretlenir; diğerleri "uygulanamaz" olarak not edilir.

---

## 🏛️ 1. Alt Uzmanlık Skilleri Dizini (Subskills Directory)

Geliştirilecek özelliğin veya refactoring ihtiyacının kapsamına göre aşağıdaki modüler alt uzmanlık skillerine delege edilir:

| Alt Uzmanlık Skilli | Kapsam ve Temel Sorumluluk | Göreli Bağlantı |
|---|---|---|
| 🖥️ **Presentation Layer** | Router ve Screen ayrımı, Pure UI (Dumb) bileşenler, Complexity-First modülerlik, Orchestrator deseni ve Headless UI. | [frontend-layer-presentation](subskills/frontend-layer-presentation/SKILL.md) |
| 🧠 **Domain Layer** | Saf TypeScript modelleri, Zod şemaları, framework-bağımsız use case fonksiyonları ve XState durum makineleri. | [frontend-layer-domain](subskills/frontend-layer-domain/SKILL.md) |
| 🔌 **Infrastructure Layer** | API Repositories, DTO-to-Domain mappers, Supabase adaptörleri ve donanımsal/güvenli depolama. | [frontend-layer-infrastructure](subskills/frontend-layer-infrastructure/SKILL.md) |
| 🔄 **State Orchestration** | State unbundling: Server State (TanStack Query), Client State (Zustand), URL State (`nuqs`) ve Form Actions. | [frontend-state-orchestration](subskills/frontend-state-orchestration/SKILL.md) |
| ⚡ **Performance & Ergonomics** | INP $\le 200\text{ ms}$, React 19 Compiler uyumu, FlashList v2, `react-native-keyboard-controller`, Safe Area. | [frontend-performance-ergonomics](subskills/frontend-performance-ergonomics/SKILL.md) |
| 🛡️ **Quality, Security & Tooling** | Testing Trophy (Vitest, RTL, Playwright, MSW v2), Nonce CSP v3, DOMPurify, Biome ve PR bundle bütçesi. | [frontend-quality-security-tooling](subskills/frontend-quality-security-tooling/SKILL.md) |

---

## 🚫 2. KRİTİK MİMARİ KISITLAMALAR (MANDATORY & STRICT)

### A. Complexity-First Modülerlik ve Monolitik Bileşen Yasağı
* **Asıl Kural (Hard Limit):** Dosyayı satır sayısı yüzünden değil, **ikinci bir sorumluluk** üstlendiğinde veya bilişsel karmaşıklık (**Cognitive Complexity $\le 15$**, **Cyclomatic Complexity $\le 12$**) aşıldığında böl. Birden fazla mantıksal alt görünümü (adım adım wizard, sekmeler, koşullu paneller) barındıran bileşenlerin tek dosyada tutulması yasaktır.
* **Esnek Satır Rehberi (Soft Advisory):** ~200 satır ideal hedeftir; **300+ satırda** bölme ihtiyacı gözden geçirilir (review noktası). Tek bir sorumluluk taşıyan ve karmaşıklığı düşük dosyalar sırf satır sayısı yüzünden yapay olarak parçalanmaz (*Shotgun Surgery* anti-pattern'ini önlemek için).
* **Muafiyetler:** Test dosyaları, Zod/TypeScript şema ve tip tanımları ile generated code için satır limiti uygulanmaz.
* Ekranlar bir **Parent Orchestrator** (sadece state ve akışı yöneten) ve `steps/` veya `components/` altında toplanan **Atomic Child Components** şeklinde ayrıştırılmalıdır.

### B. Zorunlu Ön Denetim Fazı (Audit Before Coding)
Kod yazılmadan önce hedef dosya taranır:
1. **Monolitik Yapı:** Dosya birden fazla ekranı veya adımı tek gövdede mi render ediyor?
2. **Hardcoded Metinler:** Arayüzde `t('module.key')` yerine doğrudan string var mı?
3. **Altyapı Sızıntısı:** UI bileşeni içinde doğrudan `fetch`, `axios` veya veritabanı sorgusu var mı?
* *Eylem:* İhlal tespit edilirse doğrudan kod yazılmaz; kullanıcıya refactoring planı sunulup onay alınır.

---

## 🔄 3. Katmanlar Arası Veri ve Kontrol Akışı

```mermaid
flowchart TD
    subgraph UI["1. Presentation Layer"]
        Orch["Parent Orchestrator"]
        Pure["Pure UI Components"]
        Orch --> Pure
    end

    subgraph Domain["2. Domain Layer"]
        Hook["Custom Domain Hooks"]
        UC["Use Cases & Calculators"]
        Zod["Zod Entities & Value Objects"]
        Hook --> UC
        UC --> Zod
    end

    subgraph Infra["3. Infrastructure Layer"]
        Repo["Repositories & API Clients"]
        Map["DTO Data Mappers"]
        Cache["TanStack Query Cache"]
        Repo --> Map
        Repo --> Cache
    end

    UI -->|Veri İster & Event Gönderir| Domain
    Domain -->|Sözleşme Çağrısı Yapar| Infra
```

---

## 🚀 4. Orkestrasyon ve Yürütme Adımları

Geliştirici veya agent bir ekran/modül inşa ederken şu sırayı takip eder:
1. **Domain Tanımla:** [frontend-layer-domain](subskills/frontend-layer-domain/SKILL.md) ile Zod şemasını ve iş mantığı kurallarını saf TypeScript olarak yaz ve test et.
2. **Altyapıyı Bağla:** [frontend-layer-infrastructure](subskills/frontend-layer-infrastructure/SKILL.md) ile Repository arayüzünü ve DTO mapper'ı oluştur.
3. **Durumu Orkestre Et:** [frontend-state-orchestration](subskills/frontend-state-orchestration/SKILL.md) ile TanStack Query / Zustand bağlantısını kur.
4. **Sunumu İnşa Et:** [frontend-layer-presentation](subskills/frontend-layer-presentation/SKILL.md) ile Orchestrator ve Pure UI bileşenlerini Complexity-First ve tek sorumluluk prensibine uygun yaz.
5. **Ergonomi ve Performansı Denetle:** [frontend-performance-ergonomics](subskills/frontend-performance-ergonomics/SKILL.md) ile liste sanallaştırma, keyboard ve safe area entegrasyonunu doğrula.
6. **Kalite ve Güvenlik Testlerini Koş:** [frontend-quality-security-tooling](subskills/frontend-quality-security-tooling/SKILL.md) ile Vitest/MSW testlerini yaz ve güvenlik kontrollerini tamamla.
