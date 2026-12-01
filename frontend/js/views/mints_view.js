const BGMintsView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], error: '', filter: '', busy: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    officialCount() {
      return this.rows.filter(r => r.voucher_kind === 'official' && r.status === 'active').length;
    },
    shadowDraftCount() {
      return this.rows.filter(r => r.voucher_kind === 'shadow' && r.status === 'draft').length;
    },
    blockedCount() {
      return this.rows.filter(r => r.risk_blocked === true).length;
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>铸造凭证</h2>
        <p class="hint">正式栏只数 official+active；高旗在悬禁落正式区，影子草案降旗后方可升正</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 铸造凭证</summary>
        <ul>
          <li>正式凭证：<b>{{ officialCount }}</b> · 影子草案：<b>{{ shadowDraftCount }}</b></li>
          <li>被风控拦截的意图：<b>{{ blockedCount }}</b>（拦截态由写口回传，非页面染色）</li>
          <li>乙闸：高旗下只许影子草案，降旗后新版本升正，禁止混闸</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="risk-banner block" v-if="blockedCount > 0">
        检测到 {{ blockedCount }} 个意图高旗在悬：正式铸造写口拦截中
      </div>

      <table class="data-table" v-if="filtered.length">
        <thead><tr><th>ID</th><th>凭证号</th><th>意图</th><th>类型</th><th>状态</th><th>风控写口</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.id" :class="{ 'row-blocked': r.risk_blocked }">
            <td>{{ r.id }}</td>
            <td class="mono">{{ r.voucher_code }}</td>
            <td>{{ r.intent_id }}</td>
            <td>{{ r.voucher_kind }}</td>
            <td>{{ r.status }}</td>
            <td>
              <span :class="['lamp', r.risk_blocked ? 'lamp-red' : 'lamp-green']">
                {{ r.risk_blocked ? '高旗拦铸' : '可铸' }}
              </span>
            </td>
            <td>
              <button
                v-if="r.voucher_kind === 'shadow' && r.status === 'draft'"
                class="btn small"
                :disabled="!!busy || r.risk_blocked"
                @click="promote(r)"
              >{{ r.risk_blocked ? '高旗禁升正' : '降旗后升正' }}</button>
              <span v-else class="hint">—</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">暂无记录</p>
    </section>
  `,
  async mounted() { await this.reload(); },
  watch: { refreshKey() { this.reload(); } },
  methods: {
    async reload() {
      try {
        this.rows = await BridgeAPI.list_mints();
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
    async promote(r) {
      this.busy = r.id;
      this.error = '';
      try {
        await BridgeAPI.promote_mint(r.id);
        await this.reload();
      } catch (e) {
        this.error = e.message;
      } finally {
        this.busy = '';
      }
    },
  },
};
