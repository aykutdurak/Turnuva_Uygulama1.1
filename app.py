import streamlit as st
import random
import pandas as pd

# --- SAYFA AYARLARI ---
st.set_page_config(page_title="Turnuva V3", layout="wide")

# --- CSS İLE GÖRSEL DÜZENLEME ---
st.markdown("""
<style>
    .mac-karti {
        background-color: #f0f2f6;
        padding: 15px;
        border-radius: 10px;
        margin-bottom: 10px;
        border-left: 5px solid #ff4b4b;
    }
    .skor-input input {
        text-align: center;
        font-weight: bold;
        font-size: 20px;
    }
</style>
""", unsafe_allow_html=True)

# --- SESSION STATE (BELLEK) ---
if 'stage' not in st.session_state:
    st.session_state.stage = 'giris'
if 'fikstur' not in st.session_state:
    st.session_state.fikstur = [] # [{hafta:1, maclar:[...]}]
if 'mac_sonuclari' not in st.session_state:
    st.session_state.mac_sonuclari = {}

def reset_app():
    for key in st.session_state.keys():
        del st.session_state[key]
    st.session_state.stage = 'giris'
    st.rerun()

# --- PUAN DURUMU HESAPLAMA ---
def puan_durumu_hesapla(oyuncular_listesi):
    data = {o: {'O':0, 'G':0, 'B':0, 'M':0, 'AG':0, 'YG':0, 'AV':0, 'P':0} for o in oyuncular_listesi}
    
    # Fikstür yapısı: List of Rounds -> Round is Dict {'maclar': List of Matches}
    for hafta_data in st.session_state.fikstur:
        for mac in hafta_data['maclar']:
            mid = mac['id']
            if mid in st.session_state.mac_sonuclari:
                s_ev, s_dep = st.session_state.mac_sonuclari[mid]
                
                if s_ev is not None and s_dep is not None:
                    ev = mac['ev_isim']
                    dep = mac['dep_isim']
                    
                    data[ev]['O'] += 1
                    data[dep]['O'] += 1
                    data[ev]['AG'] += s_ev
                    data[ev]['YG'] += s_dep
                    data[dep]['AG'] += s_dep
                    data[dep]['YG'] += s_ev
                    
                    if s_ev > s_dep:
                        data[ev]['P'] += 3
                        data[ev]['G'] += 1
                        data[dep]['M'] += 1
                    elif s_ev < s_dep:
                        data[dep]['P'] += 3
                        data[dep]['G'] += 1
                        data[ev]['M'] += 1
                    else:
                        data[ev]['P'] += 1
                        data[dep]['P'] += 1
                        data[ev]['B'] += 1
                        data[dep]['B'] += 1
                    
                    data[ev]['AV'] = data[ev]['AG'] - data[ev]['YG']
                    data[dep]['AV'] = data[dep]['AG'] - data[dep]['YG']

    df = pd.DataFrame.from_dict(data, orient='index')
    df.index.name = 'Oyuncu'
    return df.sort_values(by=['P', 'AV', 'AG'], ascending=False)

# --- BERGER SİSTEMİ (ROUND ROBIN) ALGORİTMASI ---
def fikstur_olustur_berger(oyuncular, takim_havuzu):
    # Oyuncu listesini kopyala
    teams = list(oyuncular)
    if len(teams) % 2 != 0:
        teams.append("BAY") # Tek sayıysa BAY ekle
    
    n = len(teams)
    total_rounds = n - 1
    mac_per_round = n // 2
    
    rounds = [] # [[(A,B), (C,D)], [(A,C), (B,D)]...]
    
    # 1. HAFTALIK EŞLEŞMELERİ OLUŞTUR
    for i in range(total_rounds):
        round_matches = []
        for j in range(mac_per_round):
            t1 = teams[j]
            t2 = teams[n - 1 - j]
            
            # BAY değilse maçı ekle
            if t1 != "BAY" and t2 != "BAY":
                # Ev sahibi - Deplasman dengesi için modüler değişim (İsteğe bağlı, burada rastgele yapıyoruz)
                if i % 2 == 0:
                    round_matches.append((t1, t2))
                else:
                    round_matches.append((t2, t1))
        
        rounds.append(round_matches)
        # Kaydırma (Round Robin Rotation) - 1. eleman sabit, diğerleri döner
        teams.insert(1, teams.pop())
    
    # Haftaları Karıştır (Hafta 1, Hafta 5 gibi sırası karışık olsun ama hafta içi maçlar sabit)
    random.shuffle(rounds)
    
    # --- TAKIM ATAMASI VE FİKSTÜR YAPILANDIRMA ---
    
    final_fikstur = []
    takim_idx = 0
    mac_id = 1
    
    # İLK YARI (Hafta 1'den N-1'e kadar)
    ilk_yari_veri = []
    
    for r_idx, match_list in enumerate(rounds):
        hafta_no = r_idx + 1
        hafta_maclari = []
        
        for p1, p2 in match_list:
            # Havuzdan takım çek
            t1 = takim_havuzu[takim_idx]
            t2 = takim_havuzu[takim_idx+1]
            takim_idx += 2
            
            # Maç objesi
            mac = {
                'id': mac_id,
                'ev_isim': p1, 'ev_takim': t1,
                'dep_isim': p2, 'dep_takim': t2,
                'orj_p1': p1, 'orj_p2': p2, # Rövanş takibi için
                'orj_t1': t1, 'orj_t2': t2
            }
            hafta_maclari.append(mac)
            mac_id += 1
            
        ilk_yari_veri.append({'hafta': hafta_no, 'tur': 'ilk', 'maclar': hafta_maclari})
    
    final_fikstur.extend(ilk_yari_veri)
    
    # İKİNCİ YARI (RÖVANŞ)
    # İlk yarıdaki haftaların aynısını alıyoruz, takımları ve ev sahibini değiştiriyoruz.
    
    ikinci_yari_veri = []
    hafta_offset = len(rounds)
    
    for r_data in ilk_yari_veri:
        hafta_no = r_data['hafta'] + hafta_offset
        yeni_maclar = []
        
        for eski_mac in r_data['maclar']:
            # Kural: "Aynı kişilerin tersi takımlar ile"
            # Eski Maç: Ali(GS) vs Veli(FB)
            # Yeni Maç: Veli(GS) vs Ali(FB) --> Ev sahibi değişti, Takımlar sahiplerine göre terslendi
            
            # Veya isteğinize göre tam tersi:
            # Ali(FB) vs Veli(GS) -> Oyuncular takımları değişti.
            
            # Uyguladığım mantık:
            # P1 (Eski Ev Sahibi) -> Şimdi Deplasman, Takımı: Eski T2 (Rakibinin takımı)
            # P2 (Eski Deplasman) -> Şimdi Ev Sahibi, Takımı: Eski T1 (Rakibinin takımı)
            
            p1 = eski_mac['orj_p1']
            p2 = eski_mac['orj_p2']
            t1 = eski_mac['orj_t1']
            t2 = eski_mac['orj_t2']
            
            yeni_mac = {
                'id': mac_id,
                'ev_isim': p2, 'ev_takim': t1, # P2, T1'i aldı (Ali'nin takımını Veli aldı)
                'dep_isim': p1, 'dep_takim': t2, # P1, T2'yi aldı (Veli'nin takımını Ali aldı)
            }
            yeni_maclar.append(yeni_mac)
            mac_id += 1
            
        ikinci_yari_veri.append({'hafta': hafta_no, 'tur': 'rovans', 'maclar': yeni_maclar})
        
    final_fikstur.extend(ikinci_yari_veri)
    
    return final_fikstur

# --- UYGULAMA AKIŞI ---

st.title("🏆 Turnuva Yöneticisi (V3.0 - Haftalık)")

if st.session_state.stage == 'giris':
    st.info("Bu sürümde 'Haftalık Lig Sistemi' kullanılır. Rövanşlar ligin ikinci yarısında başlar.")
    sayi = st.number_input("Oyuncu Sayısı", min_value=2, max_value=20, value=4)
    if st.button("Başla", type="primary"):
        st.session_state.oyuncu_sayisi = sayi
        st.session_state.stage = 'isimler'
        st.rerun()

elif st.session_state.stage == 'isimler':
    st.subheader("Oyuncular")
    with st.form("isim_form"):
        isimler = []
        cols = st.columns(2)
        for i in range(st.session_state.oyuncu_sayisi):
            with cols[i%2]:
                isimler.append(st.text_input(f"{i+1}. Oyuncu", key=f"ad_{i}"))
        
        if st.form_submit_button("Devam Et"):
            if all(isimler):
                st.session_state.oyuncular = isimler
                st.session_state.stage = 'takimlar'
                st.rerun()
            else:
                st.error("İsimleri giriniz.")

elif st.session_state.stage == 'takimlar':
    N = len(st.session_state.oyuncular)
    gerekli = N * (N - 1)
    st.subheader("Takım Havuzu")
    st.warning(f"En az **{gerekli}** takım giriniz.")
    txt = st.text_area("Takım Listesi", height=200)
    
    if st.button("Fikstür Oluştur"):
        t_list = [t.strip() for t in txt.split('\n') if t.strip()]
        if len(t_list) < gerekli:
            st.error(f"Yetersiz takım! {len(t_list)} girdiniz.")
        else:
            random.shuffle(t_list)
            st.session_state.fikstur = fikstur_olustur_berger(st.session_state.oyuncular, t_list)
            st.session_state.stage = 'fikstur'
            st.rerun()

elif st.session_state.stage == 'fikstur':
    tab1, tab2 = st.tabs(["Fikstür", "Puan Durumu"])
    
    with tab1:
        st.caption("Skorları girip Enter'a basın.")
        
        toplam_hafta = len(st.session_state.fikstur)
        
        for hafta_data in st.session_state.fikstur:
            hafta = hafta_data['hafta']
            tur = hafta_data['tur']
            
            # Devre Arası Çizgisi
            if tur == 'rovans' and st.session_state.fikstur[hafta-2]['tur'] == 'ilk': 
                st.markdown("---")
                st.markdown("<h2 style='text-align: center; color: red;'>🔥 İKİNCİ YARI (RÖVANŞLAR) 🔥</h2>", unsafe_allow_html=True)
                st.markdown("---")
            
            with st.expander(f"{hafta}. HAFTA MAÇLARI", expanded=(hafta==1)):
                for mac in hafta_data['maclar']:
                    mid = mac['id']
                    
                    # Responsive Kolonlar
                    c1, c2, c3, c4, c5 = st.columns([3, 1, 0.2, 1, 3])
                    
                    # Veriyi çek
                    skorlar = st.session_state.mac_sonuclari.get(mid, (None, None))
                    
                    with c1:
                        st.markdown(f"<div style='text-align:right'><b>{mac['ev_isim']}</b><br><small>{mac['ev_takim']}</small></div>", unsafe_allow_html=True)
                    with c2:
                        s1 = st.number_input("s1", value=skorlar[0], key=f"s1_{mid}", label_visibility="collapsed", min_value=0)
                    with c3:
                        st.markdown("<div style='text-align:center; padding-top:5px'>-</div>", unsafe_allow_html=True)
                    with c4:
                        s2 = st.number_input("s2", value=skorlar[1], key=f"s2_{mid}", label_visibility="collapsed", min_value=0)
                    with c5:
                        st.markdown(f"<div style='text-align:left'><b>{mac['dep_isim']}</b><br><small>{mac['dep_takim']}</small></div>", unsafe_allow_html=True)
                    
                    # Kaydet
                    if s1 is not None and s2 is not None:
                        st.session_state.mac_sonuclari[mid] = (s1, s2)

    with tab2:
        st.subheader("Puan Durumu")
        df = puan_durumu_hesapla(st.session_state.oyuncular)
        st.dataframe(df, use_container_width=True)
        
    if st.button("Sıfırla", type="primary"):
        reset_app()
