package com.example.rpiwifictrl.ui.navigation

import androidx.compose.runtime.Composable
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import com.example.rpiwifictrl.ui.dashboard.DashboardScreen
import com.example.rpiwifictrl.ui.deviceselect.DeviceSelectScreen
import com.example.rpiwifictrl.ui.settings.SettingsScreen
import com.example.rpiwifictrl.ui.wifi.WifiManagementScreen

/**
 * 앱 전체 네비게이션 라우트.
 *
 * 4개 화면 (DeviceSelect → Dashboard → WifiManagement / Settings).
 * 시작 화면은 항상 [Screen.DeviceSelect] — 연결되지 않은 상태에서 진입하므로.
 * 디바이스 연결 성공 시 Dashboard 로 navigate 하면서 BackStack 에서 DeviceSelect 를 pop.
 */
sealed class Screen(val route: String) {
    object DeviceSelect : Screen("device_select")
    object Dashboard : Screen("dashboard")
    object WifiManagement : Screen("wifi_management")
    object Settings : Screen("settings")
}

@Composable
fun NavGraph(navController: NavHostController) {
    NavHost(
        navController = navController,
        startDestination = Screen.DeviceSelect.route,
    ) {
        composable(Screen.DeviceSelect.route) {
            DeviceSelectScreen(
                onDeviceConnected = {
                    navController.navigate(Screen.Dashboard.route) {
                        popUpTo(Screen.DeviceSelect.route) { inclusive = true }
                    }
                },
            )
        }
        composable(Screen.Dashboard.route) {
            DashboardScreen(
                onNavigateToWifi = { navController.navigate(Screen.WifiManagement.route) },
                onNavigateToSettings = { navController.navigate(Screen.Settings.route) },
                onDisconnected = {
                    navController.navigate(Screen.DeviceSelect.route) {
                        popUpTo(Screen.Dashboard.route) { inclusive = true }
                    }
                },
            )
        }
        composable(Screen.WifiManagement.route) {
            WifiManagementScreen(onBack = { navController.popBackStack() })
        }
        composable(Screen.Settings.route) {
            SettingsScreen(
                onBack = { navController.popBackStack() },
                onDisconnected = {
                    navController.navigate(Screen.DeviceSelect.route) {
                        popUpTo(0) { inclusive = true }
                    }
                },
            )
        }
    }
}
