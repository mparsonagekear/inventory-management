<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div class="card">
      <div class="slider-row">
        <label class="slider-label" for="budget-slider">{{ t('restocking.budgetLabel') }}</label>
        <span class="slider-value">{{ formatMoney(budget) }}</span>
      </div>
      <input
        id="budget-slider"
        v-model.number="budget"
        class="budget-slider"
        type="range"
        min="0"
        max="500000"
        step="5000"
      />
      <div class="slider-scale">
        <span>{{ formatMoney(0) }}</span>
        <span>{{ formatMoney(500000) }}</span>
      </div>
    </div>

    <div v-if="confirmation" class="success-banner">
      <span>{{ t('restocking.orderPlaced', { orderNumber: confirmation.order_number, days: confirmation.lead_time_days }) }}</span>
      <router-link to="/orders">{{ t('restocking.viewOrders') }}</router-link>
    </div>
    <div v-if="submitError" class="error">{{ submitError }}</div>

    <div v-if="loading && !result" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else-if="result">
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.budget') }}</div>
          <div class="stat-value">{{ formatMoney(result.budget) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.recommendedSpend') }}</div>
          <div class="stat-value">{{ formatMoney(result.total_cost) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.remainingBudget') }}</div>
          <div class="stat-value">{{ formatMoney(result.remaining_budget) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.leadTime') }}</div>
          <div class="stat-value">{{ t('restocking.days', { count: result.lead_time_days }) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ result.items.length }})</h3>
          <button class="place-order-btn" :disabled="!canSubmit" @click="placeOrder">
            {{ submitting ? t('restocking.submitting') : t('restocking.placeOrder') }}
          </button>
        </div>
        <div v-if="result.items.length === 0" class="loading">{{ t('restocking.noRecommendations') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.name') }}</th>
                <th>{{ t('restocking.table.category') }}</th>
                <th class="num">{{ t('restocking.table.currentDemand') }}</th>
                <th class="num">{{ t('restocking.table.forecastedDemand') }}</th>
                <th class="num">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in result.items" :key="item.sku">
                <td><strong>{{ item.sku }}</strong></td>
                <td>{{ translateProductName(item.name) }}</td>
                <td>{{ item.category }}</td>
                <td class="num">{{ item.current_demand.toLocaleString() }}</td>
                <td class="num">{{ item.forecasted_demand.toLocaleString() }}</td>
                <td class="num">{{ item.quantity.toLocaleString() }}</td>
                <td class="num">{{ formatMoney(item.unit_cost) }}</td>
                <td class="num"><strong>{{ formatMoney(item.line_total) }}</strong></td>
                <td class="num">{{ t('restocking.days', { count: item.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

const { t, currentCurrency, translateProductName } = useI18n()

const currencySymbol = computed(() => (currentCurrency.value === 'JPY' ? '¥' : '$'))
const formatMoney = (value) => `${currencySymbol.value}${Number(value).toLocaleString()}`

const budget = ref(100000)
const result = ref(null)
const loading = ref(false)
const error = ref(null)
const submitting = ref(false)
const submitError = ref(null)
const confirmation = ref(null)

let debounceTimer = null
let requestId = 0

const loadRecommendations = async () => {
  const myRequest = ++requestId
  loading.value = true
  error.value = null
  try {
    const data = await api.getRestockRecommendations(budget.value)
    if (myRequest !== requestId) return
    result.value = data
  } catch (err) {
    if (myRequest !== requestId) return
    error.value = t('restocking.loadFailed') + ': ' + err.message
  } finally {
    if (myRequest === requestId) loading.value = false
  }
}

watch(budget, () => {
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(loadRecommendations, 250)
})

const canSubmit = computed(() => !!result.value && result.value.items.length > 0 && !submitting.value)

const placeOrder = async () => {
  if (!canSubmit.value) return
  submitting.value = true
  submitError.value = null
  confirmation.value = null
  try {
    const payload = {
      budget: result.value.budget,
      items: result.value.items.map(i => ({ sku: i.sku, quantity: i.quantity }))
    }
    confirmation.value = await api.createRestockOrder(payload)
    await loadRecommendations()
  } catch (err) {
    const detail = err.response?.data?.detail
    submitError.value = t('restocking.orderFailed') + ': ' + (typeof detail === 'string' ? detail : err.message)
  } finally {
    submitting.value = false
  }
}

onMounted(loadRecommendations)
onBeforeUnmount(() => clearTimeout(debounceTimer))
</script>

<style scoped>
.slider-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 0.75rem;
}

.slider-label {
  color: var(--text-muted);
  font-size: 0.875rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.slider-value {
  font-size: 1.5rem;
  font-weight: 700;
  color: var(--text-primary);
}

.budget-slider {
  width: 100%;
  accent-color: #2563eb;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  color: var(--text-muted);
  font-size: 0.75rem;
  margin-top: 0.25rem;
}

.num {
  text-align: right;
}

.place-order-btn {
  background: var(--btn-strong-bg);
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.5rem 1.25rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: var(--btn-strong-hover);
}

.place-order-btn:disabled {
  background: var(--bg-track-strong);
  cursor: not-allowed;
}

.success-banner {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: var(--success-bg-soft);
  border: 1px solid var(--success-border);
  color: var(--success-text);
  padding: 1rem;
  border-radius: 8px;
  margin-bottom: 1.25rem;
  font-size: 0.938rem;
}

.success-banner a {
  color: var(--accent-text);
  font-weight: 600;
  text-decoration: none;
}

.success-banner a:hover {
  text-decoration: underline;
}
</style>
