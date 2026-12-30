package com.traderprp.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.rememberDrawerState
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

private data class SnapshotData(
    val meta: SnapshotMeta,
    val intraday: List<Recommendation>,
    val swing: List<Recommendation>,
    val intradayBudgetPool: List<Recommendation>,
    val swingBudgetPool: List<Recommendation>
)

private data class DrawerEntry(val title: String, val emoji: String)

private val drawerGroups = listOf(
    "Picks" to listOf(
        DrawerEntry("Home", "🏠"),
        DrawerEntry("Intraday plan", "⚡"),
        DrawerEntry("Swing plan", "📈"),
        DrawerEntry("Recommendations", "⭐")
    ),
    "My trades" to listOf(
        DrawerEntry("Trade monitor", "🎯"),
        DrawerEntry("Saved watchlist", "📌")
    ),
    "Market" to listOf(
        DrawerEntry("Market breadth", "📊"),
        DrawerEntry("Sector rotation", "🔄"),
        DrawerEntry("NSE MCP research", "🌐"),
        DrawerEntry("Intraday analyzer", "🔬"),
        DrawerEntry("Backtest", "🧪")
    ),
    "System" to listOf(
        DrawerEntry("Scanner", "📡"),
        DrawerEntry("Stock universe", "📚"),
        DrawerEntry("Excel utility", "📄")
    )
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
                    loadSnapshot = { fetchSnapshot(BuildConfig.API_BASE_URL) }
                )
            }
        }
    }
}

@androidx.compose.runtime.Composable
private fun TraderPrpHome(
    apiBaseUrl: String,
    loadSnapshot: suspend () -> SnapshotData
) {
    var snapshotData by remember { mutableStateOf<SnapshotData?>(null) }
    var selectedKind by remember { mutableStateOf("intraday") }
    var selectedBudget by remember { mutableStateOf<String?>(null) }
    val meta = snapshotData?.meta
    val rows = remember(snapshotData, selectedKind, selectedBudget) {
        val data = snapshotData
        if (data == null) emptyList() else {
            val baseRows = when {
                selectedKind == "intraday" && selectedBudget == null -> data.intraday
                selectedKind == "swing" && selectedBudget == null -> data.swing
                selectedKind == "intraday" -> data.intradayBudgetPool
                else -> data.swingBudgetPool
            }
            val filtered = when (selectedBudget) {
                "under_500" -> baseRows.filter { it.price.toPriceOrNull()?.let { price -> price < 500.0 } == true }
                "under_1000" -> baseRows.filter { it.price.toPriceOrNull()?.let { price -> price < 1000.0 } == true }
                "under_2000" -> baseRows.filter { it.price.toPriceOrNull()?.let { price -> price < 2000.0 } == true }
                "above_2000" -> baseRows.filter { it.price.toPriceOrNull()?.let { price -> price > 2000.0 } == true }
                else -> baseRows
            }
            filtered.take(10)
        }
    }
    var selectedPage by remember { mutableStateOf("Home") }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val drawerState = rememberDrawerState(initialValue = DrawerValue.Closed)

    fun refresh() {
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
                snapshotData = loadSnapshot()
            } catch (e: Exception) {
                error = e.message ?: "Could not connect to the TraderPrp API."
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(Unit) { refresh() }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(
                drawerContainerColor = Color(0xFF101A2B),
                drawerContentColor = Color.White,
                modifier = Modifier.width(310.dp)
            ) {
                Text(
                    "TraderPrp",
                    modifier = Modifier.padding(start = 22.dp, top = 28.dp, bottom = 4.dp),
                    color = Color.White,
                    fontSize = 23.sp,
                    fontWeight = FontWeight.Bold
                )
                Text(
                    "TRADING INTELLIGENCE",
                    modifier = Modifier.padding(start = 22.dp, bottom = 20.dp),
                    color = Muted,
                    fontSize = 10.sp,
                    letterSpacing = 2.sp
                )
                Column(
                    modifier = Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
                        .padding(horizontal = 10.dp, vertical = 4.dp),
                    verticalArrangement = Arrangement.spacedBy(3.dp)
                ) {
                    drawerGroups.forEach { (group, entries) ->
                        Text(
                            group,
                            modifier = Modifier.padding(start = 12.dp, top = 17.dp, bottom = 7.dp),
                            color = Muted,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Medium
                        )
                        entries.forEach { entry ->
                            NavigationDrawerItem(
                                label = { Text(entry.title, fontSize = 14.sp) },
                                icon = { Text(entry.emoji, fontSize = 19.sp) },
                                selected = selectedPage == entry.title,
                                onClick = {
                                    selectedPage = entry.title
                                    when (entry.title) {
                                        "Home", "Intraday plan" -> {
                                            selectedKind = "intraday"
                                            selectedBudget = null
                                            refresh()
                                        }
                                        "Swing plan" -> {
                                            selectedKind = "swing"
                                            selectedBudget = null
                                            refresh()
                                        }
                                    }
                                    scope.launch { drawerState.close() }
                                },
                                colors = androidx.compose.material3.NavigationDrawerItemDefaults.colors(
                                    selectedContainerColor = Color(0xFF394454),
                                    selectedTextColor = Color.White,
                                    selectedIconColor = Color.White,
                                    unselectedTextColor = Muted,
                                    unselectedIconColor = Muted
                                ),
                                shape = RoundedCornerShape(12.dp)
                            )
                        }
                    }
                    Spacer(Modifier.height(14.dp))
                }
            }
        }
    ) {
        Surface(modifier = Modifier.fillMaxSize(), color = Ink) {
            Column(
                modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                    .padding(horizontal = 18.dp, vertical = 22.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Button(
                        onClick = { scope.launch { drawerState.open() } },
                        colors = ButtonDefaults.buttonColors(containerColor = Panel),
                        shape = RoundedCornerShape(10.dp)
                    ) { Text("☰", fontSize = 20.sp) }
                    Column(modifier = Modifier.weight(1f).padding(start = 10.dp)) {
                        Text("TraderPrp", fontSize = 23.sp, fontWeight = FontWeight.Bold, color = Color.White)
                        Text(selectedPage.uppercase(), fontSize = 10.sp, letterSpacing = 1.5.sp, color = Muted)
                    }
                    Text(
                        if (meta == null) "● CONNECTING" else "● CONNECTED",
                        color = if (meta == null) Accent else Positive,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                }

                if (selectedPage == "Home" || selectedPage == "Intraday plan" || selectedPage == "Swing plan") {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(if (selectedPage == "Home") "Market overview" else selectedPage,
                            fontSize = 19.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                        Button(onClick = { refresh() }, enabled = !loading) { Text("Refresh") }
                    }
                    Box(modifier = Modifier.fillMaxWidth().background(Panel, RoundedCornerShape(16.dp)).padding(16.dp)) {
                        Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
                            if (loading) CircularProgressIndicator(color = Accent, modifier = Modifier.height(24.dp))
                            Text("Official NSE + BSE scanner", color = Color.White, fontWeight = FontWeight.SemiBold)
                            Text(meta?.let {
                                "Scan date: ${it.scanDate}\nUpdated: ${it.lastUpdated}\nCoverage: ${it.analysed} / ${it.universe} analysed\nStatus: ${it.status}"
                            } ?: "The Android app reads the existing TraderPrp scanner snapshot. No recommendations are generated on the phone.",
                                color = Muted, fontSize = 12.sp, lineHeight = 18.sp)
                            if (meta != null) Text(meta!!.source, color = Positive, fontSize = 11.sp)
                            if (error != null) Text(error!!, color = Color(0xFFFF8A8A), fontSize = 12.sp)
                        }
                    }
                    if (selectedPage == "Home") {
                        Text("Trade plans", fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            ChoiceButton("INTRADAY", selectedKind == "intraday", Modifier.weight(1f)) {
                                selectedKind = "intraday"; selectedBudget = null; refresh("intraday", null)
                            }
                            ChoiceButton("SWING", selectedKind == "swing", Modifier.weight(1f)) {
                                selectedKind = "swing"; selectedBudget = null; refresh("swing", null)
                            }
                        }
                    }
                    Text("Budget filters", fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            BudgetButton("Under ₹500", "under_500", selectedBudget, Modifier.weight(1f)) {
                                selectedBudget = it; Unit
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
                    Text(if (selectedBudget == null) "Top recommendations" else "Filtered recommendations",
                        fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
                    if (!loading && rows.isEmpty() && error == null && meta != null) {
                        Text("No qualifying recommendations for this selection.", color = Muted, fontSize = 13.sp)
                    }
                    rows.forEach { row -> RecommendationCard(row) }
                    Text(
                        "Research based on official NSE/BSE daily data. EOD levels are reference levels, not live entry signals. ${meta?.scanDate ?: ""}",
                        color = Muted, fontSize = 11.sp, lineHeight = 16.sp
                    )
                } else {
                    val detail = moduleDescription(selectedPage)
                    Column(
                        modifier = Modifier.fillMaxWidth().background(Panel, RoundedCornerShape(16.dp)).padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Text(detail.first, color = Color.White, fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
                        Text(detail.second, color = Muted, fontSize = 13.sp, lineHeight = 19.sp)
                        Text("This section is listed in the Android navigation. Its dedicated Android screen and data connection are pending; the existing web dashboard remains available for this module.",
                            color = Color(0xFFFFC766), fontSize = 12.sp, lineHeight = 18.sp)
                    }
                }
            }
        }
    }
}

private fun moduleDescription(page: String): Pair<String, String> = when (page) {
    "Recommendations" -> "Stock recommendations" to "Research-ranked stock ideas with score, setup quality, entry reference, targets and risk notes."
    "Trade monitor" -> "Trade monitor" to "Track selected trades, planned levels and status without placing broker orders."
    "Saved watchlist" -> "Saved watchlist" to "Keep shortlisted NSE and BSE symbols together for follow-up."
    "Market breadth" -> "Market breadth" to "Review participation and advance/decline strength across the market."
    "Sector rotation" -> "Sector rotation" to "Compare sector strength and identify improving or weakening groups."
    "NSE MCP research" -> "NSE research" to "Explore exchange-sourced market research and official market information."
    "Intraday analyzer" -> "Intraday analyzer" to "Inspect intraday price behaviour and setup conditions when supported market data is available."
    "Backtest" -> "Strategy backtest" to "Review historical strategy performance, trade statistics and risk metrics."
    "Scanner" -> "Scanner status" to "Check scan coverage, data freshness and official NSE/BSE source status."
    "Stock universe" -> "Stock universe" to "Browse the supported NSE and BSE cash-equity universe."
    "Excel utility" -> "Excel utility" to "Tools for working with scanner exports and spreadsheet-based analysis."
    else -> page to "TraderPrp module."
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

private suspend fun fetchSnapshot(base: String): SnapshotData =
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
        SnapshotData(
            meta = meta,
            intraday = parseRecommendations(json.optJSONArray("intraday") ?: JSONArray()),
            swing = parseRecommendations(json.optJSONArray("swing") ?: JSONArray()),
            intradayBudgetPool = parseRecommendations(json.optJSONArray("intraday_budget_pool")
                ?: json.optJSONArray("intraday") ?: JSONArray()),
            swingBudgetPool = parseRecommendations(json.optJSONArray("swing_budget_pool")
                ?: json.optJSONArray("swing") ?: JSONArray())
        )
    }

private fun String.toPriceOrNull(): Double? =
    replace(",", "").replace("₹", "").trim().toDoubleOrNull()

private fun getJson(base: String, path: String): JSONObject {
    val connection = (URL(base.trimEnd('/') + "/" + path).openConnection() as HttpURLConnection)
    connection.requestMethod = "GET"
    connection.connectTimeout = 60000
    connection.readTimeout = 60000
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
