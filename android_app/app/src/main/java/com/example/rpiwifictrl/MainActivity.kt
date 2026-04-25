package com.example.rpiwifictrl

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import androidx.navigation.compose.rememberNavController
import com.example.rpiwifictrl.ui.navigation.NavGraph
import com.example.rpiwifictrl.ui.theme.AppTheme
import dagger.hilt.android.AndroidEntryPoint

/**
 * 단일 Activity 진입점 (Single-Activity Architecture).
 *
 * - `enableEdgeToEdge()` 로 시스템 바 영역까지 그리고, Compose 측에서 WindowInsets 로 패딩 처리.
 * - `@AndroidEntryPoint` 로 Hilt DI 활성화 — ViewModel 들이 `hiltViewModel()` 로 주입 가능.
 * - 실제 화면 구성/네비게이션은 [NavGraph](ui/navigation/NavGraph.kt) 에서 처리 (UI 에이전트 작성).
 */
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            AppTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val navController = rememberNavController()
                    NavGraph(navController = navController)
                }
            }
        }
    }
}
