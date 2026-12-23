package com.traderprp.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val Ink = Color(0xFF080B12)
private val Panel = Color(0xFF121826)
private val Muted = Color(0xFF91A0B7)
private val Accent = Color(0xFF8B7CFF)
private val Positive = Color(0xFF38D996)

private data class Recommendation(
    val company: String,
    val symbol: String,
    val exchange: String,
    val price: String,
    val score: String,
    val stars: String,
    val entry: String,
    val stop: String,
    val t1: String,
    val t2: String,
    val t3: String,
    val riskReward: String,
    val reason: String,
    val risks: String
)

private data class SnapshotMeta(
    val scanDate: String,
    val lastUpdated: String,
    val source: String,
    val status: String,
    val analysed: String,
    val universe: String
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(
                background = Ink,
                surface = Panel,
                primary = Accent,
                secondary = Positive,
                onBackground = Color.White,
                onSurface = Color.White
            )) {
                TraderPrpHome(
                    apiBaseUrl = BuildConfig.API_BASE_URL,
                    loadSnapshot = { fetchSnapshot(BuildConfig.API_BASE_URL) },
                    loadRecommendations = { kind, budget ->
                        fetchRecommendations(BuildConfig.API_BASE_URL, kind, budget)
                    }
                )
            }
        }
    }
}

@androidx.compose.runtime.Composable
private fun TraderPrpHome(
    apiBaseUrl: String,
    loadSnapshot: suspend () -> Pair<SnapshotMeta, List<Recommendation>>,
    loadRecommendations: suspend (String, String?) -> List<Recommendation>
) {
    var meta by remember { mutableStateOf<SnapshotMeta?>(null) }
    var rows by remember { mutableStateOf<List<Recommendation>>(emptyList()) }
    var selectedKind by remember { mutableStateOf("intraday") }
    var selectedBudget by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    fun refresh(kind: String = selectedKind, budget: String? = selectedBudget) {
        if (apiBaseUrl.isBlank()) {
            error = "API address is not configured yet. The scanner and dashboard remain unchanged."
            return
        }
        if (!apiBaseUrl.startsWith("https://")) {
            error = "For security, TraderPrp requires an HTTPS API address."
            return
        }
        scope.launch {
            loading = true
            error = null
            try {
                val result = loadSnapshot()
                meta = result.first
                rows = if (kind == "intraday" && budget == null) {
                    result.second
                } else {
                    loadRecommendations(kind, budget)
                }
            } catch (e: Exception) {
                error = e.message ?: "Could not connect to the TraderPrp API."
                rows = emptyList()
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(Unit) { refresh() }

    Surface(modifier = Modifier.fillMaxSize(), color = Ink) {
        Column(
            modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("TraderPrp", fontSize = 27.sp, fontWeight = FontWeight.Bold, color = Color.White)
                    Text("TRADING INTELLIGENCE", fontSize = 10.sp, letterSpacing = 2.sp, color = Muted)
                }
                Text(if (meta == null) "● CONNECTING" else "● CONNECTED",
                    color = if (meta == null) Accent else Positive, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Market overview", fontSize = 19.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                Button(onClick = { refresh() }, enabled = !loading) { Text("Refresh") }
            }
            Box(modifier = Modifier.fillMaxWidth().background(Panel, RoundedCornerShape(16.dp)).padding(16.dp)) {
                Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    if (loading) CircularProgressIndicator(color = Accent, modifier = Modifier.height(24.dp))
                    Text(meta?.let { "Official NSE + BSE scanner" } ?: "Scanner connection",
                        color = Color.White, fontWeight = FontWeight.SemiBold)
                    Text(meta?.let {
                        "Scan date: ${it.scanDate}\nUpdated: ${it.lastUpdated}\nCoverage: ${it.analysed} / ${it.universe} analysed\nStatus: ${it.status}"
                    } ?: "The Android app reads the existing TraderPrp scanner snapshot. No recommendations are generated on the phone.",
                        color = Muted, fontSize = 12.sp, lineHeight = 18.sp)
                    if (meta != null) Text(meta!!.source, color = Positive, fontSize = 11.sp)
                    if (error != null) Text(error!!, color = Color(0xFFFF8A8A), fontSize = 12.sp)
                }
            }

            Text("Trade plans", fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                ChoiceButton("INTRADAY", selectedKind == "intraday", Modifier.weight(1f)) {
                    selectedKind = "intraday"; selectedBudget = null; refresh("intraday", null)
                }
                ChoiceButton("SWING", selectedKind == "swing", Modifier.weight(1f)) {
                    selectedKind = "swing"; selectedBudget = null; refresh("swing", null)
                }
            }

            Text("Budget filters", fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    BudgetButton("Under ₹500", "under_500", selectedBudget, Modifier.weight(1f)) {
                        selectedBudget = it; refresh(selectedKind, it)
                    }
                    BudgetButton("Under ₹1,000", "under_1000", selectedBudget, Modifier.weight(1f)) {
                        selectedBudget = it; refresh(selectedKind, it)
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    BudgetButton("Under ₹2,000", "under_2000", selectedBudget, Modifier.weight(1f)) {
                        selectedBudget = it; refresh(selectedKind, it)
                    }
                    BudgetButton("Above ₹2,000", "above_2000", selectedBudget, Modifier.weight(1f)) {
                        selectedBudget = it; refresh(selectedKind, it)
                    }
                }
            }

            Text(
                if (selectedBudget == null) "Top recommendations" else "Filtered recommendations",
                fontSize = 18.sp, fontWeight = FontWeight.SemiBold
            )
            if (!loading && rows.isEmpty() && error == null && meta != null) {
                Text("No qualifying recommendations for this selection.", color = Muted, fontSize = 13.sp)
            }
            rows.forEach { row -> RecommendationCard(row) }
            Text(
                "Research based on official NSE/BSE daily data. EOD levels are reference levels, not live entry signals. ${meta?.scanDate ?: ""}",
                color = Muted, fontSize = 11.sp, lineHeight = 16.sp
            )
        }
    }
}

@androidx.compose.runtime.Composable
private fun ChoiceButton(label: String, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Button(onClick = onClick, modifier = modifier.height(46.dp),
        colors = ButtonDefaults.buttonColors(containerColor = if (selected) Accent else Panel,
            contentColor = Color.White), shape = RoundedCornerShape(11.dp)) {
        Text(label, fontSize = 11.sp, fontWeight = FontWeight.Bold)
    }
}

@androidx.compose.runtime.Composable
private fun BudgetButton(label: String, value: String, selected: String?, modifier: Modifier, onSelect: (String?) -> Unit) {
    Button(onClick = { onSelect(if (selected == value) null else value) }, modifier = modifier.height(46.dp),
        colors = ButtonDefaults.buttonColors(containerColor = if (selected == value) Accent else Panel,
            contentColor = Color.White), shape = RoundedCornerShape(11.dp)) {
        Text(label, fontSize = 10.sp)
    }
}

@androidx.compose.runtime.Composable
private fun RecommendationCard(row: Recommendation) {
    Column(modifier = Modifier.fillMaxWidth().background(Panel, RoundedCornerShape(15.dp)).padding(15.dp),
        verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(row.company, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                Text("${row.symbol} · ${row.exchange}", color = Muted, fontSize = 11.sp)
            }
            Text("${row.stars} ★  ${row.score}", color = Positive, fontWeight = FontWeight.Bold, fontSize = 12.sp)
        }
        Text("EOD price ₹${row.price}", color = Color.White, fontWeight = FontWeight.SemiBold)
        Text("Entry ₹${row.entry}   SL ₹${row.stop}", color = Muted, fontSize = 12.sp)
        Text("T1 ₹${row.t1}   T2 ₹${row.t2}   T3 ₹${row.t3}", color = Muted, fontSize = 12.sp)
        Text("Risk / Reward: ${row.riskReward}", color = Accent, fontSize = 12.sp)
        if (row.reason.isNotBlank()) Text(row.reason, color = Color.White, fontSize = 12.sp)
        if (row.risks.isNotBlank()) Text("Risk: ${row.risks}", color = Color(0xFFFFC766), fontSize = 11.sp)
    }
}

private suspend fun fetchSnapshot(base: String): Pair<SnapshotMeta, List<Recommendation>> =
    withContext(Dispatchers.IO) {
        val json = getJson(base, "v1/snapshot")
        val coverage = json.optJSONObject("coverage") ?: JSONObject()
        val meta = SnapshotMeta(
            scanDate = json.optString("scan_date", "—"),
            lastUpdated = json.optString("last_updated", "—"),
            source = json.optString("source", "—"),
            status = json.optString("scan_status", "unknown"),
            analysed = coverage.optString("analysed", "0"),
            universe = coverage.optString("universe", "0")
        )
        meta to parseRecommendations(json.optJSONArray("intraday") ?: JSONArray())
    }

private suspend fun fetchRecommendations(base: String, kind: String, budget: String?): List<Recommendation> =
    withContext(Dispatchers.IO) {
        val query = "v1/recommendations?kind=$kind" + (budget?.let { "&budget=$it" } ?: "")
        parseRecommendations(getJson(base, query).optJSONArray("recommendations") ?: JSONArray())
    }

private fun getJson(base: String, path: String): JSONObject {
    val connection = (URL(base.trimEnd('/') + "/" + path).openConnection() as HttpURLConnection)
    connection.requestMethod = "GET"
    connection.connectTimeout = 10000
    connection.readTimeout = 15000
    connection.setRequestProperty("Accept", "application/json")
    try {
        val status = connection.responseCode
        val stream = if (status in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
        if (status !in 200..299) throw IllegalStateException("TraderPrp API returned HTTP $status: $body")
        return JSONObject(body)
    } finally {
        connection.disconnect()
    }
}

private fun parseRecommendations(array: JSONArray): List<Recommendation> =
    (0 until array.length()).mapNotNull { index ->
        val item = array.optJSONObject(index) ?: return@mapNotNull null
        Recommendation(
            company = item.optString("Company", item.optString("company", "Name unavailable")),
            symbol = item.optString("Symbol", item.optString("symbol", "—")),
            exchange = item.optString("Exchange", item.optString("exchange", "—")),
            price = item.optString("Price", "—"),
            score = item.optString("Score", "—"),
            stars = item.optString("Stars", "—"),
            entry = item.optString("Entry ref", "—"),
            stop = item.optString("Stop-loss", "—"),
            t1 = item.optString("T1", "—"),
            t2 = item.optString("T2", "—"),
            t3 = item.optString("T3", "—"),
            riskReward = item.optString("Risk/reward", "—"),
            reason = item.optString("Reason", ""),
            risks = item.optString("Risks", "")
        )
    }
