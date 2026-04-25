package com.example.rpiwifictrl.di

import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.content.Context
import com.example.rpiwifictrl.data.BluetoothSppClient
import com.example.rpiwifictrl.data.WifiControlRepository
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import javax.inject.Singleton

/**
 * 애플리케이션 전역 싱글톤 의존성 정의.
 *
 * 모든 컴포넌트(Activity/ViewModel/Repository)가 동일한 인스턴스를 공유한다.
 * - `BluetoothAdapter`: 장치가 BT를 지원하지 않는 경우 null. 실제 RPi 시나리오에선 항상 non-null.
 * - `Json`: NDJSON 파싱 시 알 수 없는 키는 무시(`ignoreUnknownKeys`), 기본값 직렬화 포함(`encodeDefaults`).
 * - `BluetoothSppClient`: 단일 RFCOMM 소켓 + 자동 재연결 + 라인 수신 채널.
 * - `WifiControlRepository`: 클라이언트 위에 NDJSON Request/Response 매칭 + Event 브로드캐스트 layer.
 */
@Module
@InstallIn(SingletonComponent::class)
object AppModule {
    @Provides
    @Singleton
    fun provideBluetoothAdapter(@ApplicationContext ctx: Context): BluetoothAdapter? {
        val mgr = ctx.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager?
        return mgr?.adapter
    }

    @Provides
    @Singleton
    fun provideJson(): Json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        classDiscriminator = "type"
    }

    @Provides
    @Singleton
    fun provideBluetoothSppClient(adapter: BluetoothAdapter?): BluetoothSppClient =
        BluetoothSppClient(adapter)

    @Provides
    @Singleton
    fun provideWifiControlRepository(
        client: BluetoothSppClient,
        json: Json,
    ): WifiControlRepository = WifiControlRepository(client, json)
}
