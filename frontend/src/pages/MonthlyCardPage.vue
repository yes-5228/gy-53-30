<script setup>
import { onMounted, reactive, ref, computed } from "vue";
import { parkingApi } from "../api/parking";
import StatusBadge from "../components/StatusBadge.vue";

const cards = ref([]);
const message = ref("");
const activeTab = ref("single");

const form = reactive({
  holder_name: "",
  phone: "",
  plate_number: "",
  start_date: new Date().toISOString().slice(0, 10),
  end_date: "",
  fee: 360,
});

const batchText = ref("");
const batchImporting = ref(false);
const batchResult = ref(null);

const batchPlaceholder = `支持 CSV 或 JSON 格式批量导入。

CSV 格式示例（第一行为表头）：
holder_name,phone,plate_number,start_date,end_date,fee
张三,13800138000,沪A12345,2026-01-01,2026-12-31,360
李四,13900139000,沪B67890,2026-01-01,2026-06-30,180

JSON 格式示例：
[
  {"holder_name":"张三","phone":"13800138000","plate_number":"沪A12345","start_date":"2026-01-01","end_date":"2026-12-31","fee":360}
]`;

async function loadCards() {
  const data = await parkingApi.getCards();
  cards.value = data.items;
}

async function createCard() {
  message.value = "";
  try {
    await parkingApi.createCard(form);
    Object.assign(form, {
      holder_name: "",
      phone: "",
      plate_number: "",
      start_date: new Date().toISOString().slice(0, 10),
      end_date: "",
      fee: 360,
    });
    await loadCards();
    message.value = "月卡办理成功";
  } catch (err) {
    message.value = err.message;
  }
}

async function setStatus(card, status) {
  await parkingApi.updateCard(card.id, { status });
  await loadCards();
}

function parseBatchText(text) {
  const trimmed = text.trim();
  if (!trimmed) return [];

  if (trimmed.startsWith("[") || trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed);
      return Array.isArray(parsed) ? parsed : [parsed];
    } catch {
    }
  }

  const lines = trimmed.split(/\r?\n/).filter((l) => l.trim());
  if (lines.length === 0) return [];

  const headers = lines[0].split(",").map((h) => h.trim());
  const items = [];
  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(",").map((c) => c.trim());
    const obj = {};
    headers.forEach((h, idx) => {
      obj[h] = cols[idx] ?? "";
    });
    items.push(obj);
  }
  return items;
}

async function handleBatchImport() {
  message.value = "";
  batchResult.value = null;

  if (!batchText.value.trim()) {
    message.value = "请输入要导入的数据";
    return;
  }

  let items;
  try {
    items = parseBatchText(batchText.value);
  } catch (err) {
    message.value = "数据格式解析失败，请检查 CSV 或 JSON 格式";
    return;
  }

  if (!items || items.length === 0) {
    message.value = "未解析到有效数据";
    return;
  }

  batchImporting.value = true;
  try {
    const result = await parkingApi.batchImportCards({ items });
    batchResult.value = result;
    await loadCards();
  } catch (err) {
    message.value = err.message;
  } finally {
    batchImporting.value = false;
  }
}

function clearBatch() {
  batchText.value = "";
  batchResult.value = null;
  message.value = "";
}

const totalCount = computed(() => {
  if (!batchResult.value) return 0;
  return batchResult.value.success_count + batchResult.value.failure_count;
});

onMounted(loadCards);
</script>

<template>
  <div class="page-stack two-column">
    <section>
      <header class="page-header compact">
        <div>
          <h2>月卡办理</h2>
          <p>登记车主、车牌、有效期与费用。</p>
        </div>
      </header>

      <div class="tab-bar">
        <button
          class="tab-btn"
          :class="{ active: activeTab === 'single' }"
          @click="activeTab = 'single'"
        >
          单个办理
        </button>
        <button
          class="tab-btn"
          :class="{ active: activeTab === 'batch' }"
          @click="activeTab = 'batch'"
        >
          批量导入
        </button>
      </div>

      <form v-if="activeTab === 'single'" class="form-panel" @submit.prevent="createCard">
        <label>车主姓名<input v-model="form.holder_name" required /></label>
        <label>手机号<input v-model="form.phone" required /></label>
        <label>车牌号<input v-model="form.plate_number" required /></label>
        <label>开始日期<input v-model="form.start_date" type="date" required /></label>
        <label>结束日期<input v-model="form.end_date" type="date" required /></label>
        <label>费用<input v-model.number="form.fee" type="number" min="0" required /></label>
        <button class="primary-button" type="submit">办理月卡</button>
        <p v-if="message && activeTab === 'single'" class="hint-text">{{ message }}</p>
      </form>

      <div v-if="activeTab === 'batch'" class="form-panel batch-panel">
        <label class="textarea-label">
          批量导入数据
          <textarea
            v-model="batchText"
            :placeholder="batchPlaceholder"
            rows="14"
            spellcheck="false"
          ></textarea>
        </label>
        <div class="batch-actions">
          <button
            class="primary-button"
            type="button"
            :disabled="batchImporting"
            @click="handleBatchImport"
          >
            {{ batchImporting ? "导入中..." : "开始导入" }}
          </button>
          <button class="secondary-button" type="button" @click="clearBatch">
            清空
          </button>
        </div>
        <p v-if="message && activeTab === 'batch'" class="hint-text">{{ message }}</p>

        <div v-if="batchResult" class="batch-result">
          <div class="result-summary">
            <div class="summary-card total">
              <div class="summary-num">{{ totalCount }}</div>
              <div class="summary-label">总条数</div>
            </div>
            <div class="summary-card success">
              <div class="summary-num">{{ batchResult.success_count }}</div>
              <div class="summary-label">成功</div>
            </div>
            <div class="summary-card failure">
              <div class="summary-num">{{ batchResult.failure_count }}</div>
              <div class="summary-label">失败</div>
            </div>
          </div>

          <div v-if="batchResult.failure_count > 0" class="failure-list">
            <h4>失败明细</h4>
            <div
              v-for="(f, idx) in batchResult.failures"
              :key="idx"
              class="failure-item"
            >
              <div class="failure-header">
                <span class="failure-row">第 {{ f.row }} 行</span>
                <span class="failure-plate">{{ f.plate_number || "无车牌" }}</span>
                <span class="failure-holder">{{ f.holder_name || "无姓名" }}</span>
              </div>
              <ul class="failure-reasons">
                <li v-for="(reason, ri) in f.reasons" :key="ri">{{ reason }}</li>
              </ul>
            </div>
          </div>

          <div v-if="batchResult.success_count > 0 && batchResult.failure_count === 0" class="all-success">
            <span class="success-icon">✓</span>
            全部导入成功！
          </div>
        </div>
      </div>
    </section>

    <section class="table-section">
      <h3>月卡列表</h3>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>车主</th>
              <th>车牌</th>
              <th>有效期</th>
              <th>费用</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="card in cards" :key="card.id">
              <td>{{ card.holder_name }}</td>
              <td>{{ card.plate_number }}</td>
              <td>{{ card.start_date }} 至 {{ card.end_date }}</td>
              <td>¥{{ card.fee }}</td>
              <td><StatusBadge :status="card.status" /></td>
              <td>
                <select :value="card.status" @change="setStatus(card, $event.target.value)">
                  <option value="active">有效</option>
                  <option value="paused">暂停</option>
                  <option value="expired">到期</option>
                </select>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
