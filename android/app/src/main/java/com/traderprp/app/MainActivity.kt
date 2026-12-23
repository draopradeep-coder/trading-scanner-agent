package com.traderprp.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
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
                TraderPrpHome()
            }
        }
    }
}

@Composable
private fun TraderPrpHome() {
    Surface(modifier = Modifier.fillMaxSize(), color = Ink) {
        Column(
            modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("TraderPrp", fontSize = 27.sp, fontWeight = FontWeight.Bold, color = Color.White)
                    Text("TRADING INTELLIGENCE", fontSize = 10.sp, letterSpacing = 2.sp, color = Muted)
                }
                Text("●  API SETUP", color = Accent, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
            }

            Text("Market overview", fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
            Box(
                modifier = Modifier.fillMaxWidth().background(Panel, RoundedCornerShape(18.dp)).padding(18.dp)
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Scanner connection pending", color = Color.White, fontWeight = FontWeight.SemiBold)
                    Text(
                        "The native app shell is ready. The secure TraderPrp API must be deployed and connected before market data or recommendations can appear.",
                        color = Muted,
                        fontSize = 13.sp,
                        lineHeight = 19.sp
                    )
                }
            }

            Text("Trade plans", fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                PlanTile("INTRADAY", Modifier.weight(1f))
                PlanTile("SWING", Modifier.weight(1f))
            }

            Text("Budget filters", fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    BudgetChip("Under ₹500", Modifier.weight(1f))
                    BudgetChip("Under ₹1,000", Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    BudgetChip("Under ₹2,000", Modifier.weight(1f))
                    BudgetChip("Above ₹2,000", Modifier.weight(1f))
                }
            }

            Spacer(modifier = Modifier.height(2.dp))
            Text(
                "Research based on official NSE/BSE daily data. EOD levels are not live entry signals.",
                color = Muted,
                fontSize = 11.sp,
                lineHeight = 16.sp
            )
        }
    }
}

@Composable
private fun PlanTile(label: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.background(Panel, RoundedCornerShape(16.dp)).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Text(label, color = Accent, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
        Text("Awaiting API", color = Muted, fontSize = 12.sp)
    }
}

@Composable
private fun BudgetChip(label: String, modifier: Modifier = Modifier) {
    Button(
        onClick = { },
        modifier = modifier.height(46.dp),
        colors = ButtonDefaults.buttonColors(containerColor = Panel, contentColor = Color.White),
        shape = RoundedCornerShape(12.dp)
    ) {
        Text(label, fontSize = 11.sp)
    }
}
