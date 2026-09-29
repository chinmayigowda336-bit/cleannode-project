package com.example.firebase

import android.util.Log
import com.example.data.model.CitizenReportEntity
import com.example.data.model.CleaningDutyEntity
import com.example.data.model.EscalationEntity
import com.example.data.model.FacilityEntity
import com.google.firebase.database.FirebaseDatabase
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.ListenerRegistration
import kotlinx.coroutines.tasks.await

import com.example.data.model.UserEntity
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object FirebaseSyncService {

    private const val TAG = "CleanNodeFirebaseSync"

    private val firestore by lazy { FirebaseFirestore.getInstance() }
    private val realtimeDb by lazy {
        FirebaseDatabase.getInstance("https://cleannode-smartsanitation-default-rtdb.firebaseio.com")
    }

    /**
     * Pushes user login session and profile to Firestore for auditing and role verification
     */
    suspend fun syncUserLogin(user: UserEntity, email: String? = null, firebaseUid: String? = null) {
        try {
            val docKey = firebaseUid ?: (email?.replace(".", "_")?.replace("@", "_") ?: user.phoneNumber.replace("+", "").replace(" ", "").trim())
            val dateStr = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.getDefault()).format(Date(user.lastLoginTime))
            val userData = hashMapOf<String, Any>(
                "uid" to (firebaseUid ?: ""),
                "phoneNumber" to user.phoneNumber,
                "email" to (email ?: ""),
                "name" to user.name,
                "role" to user.role.name,
                "preferredLanguage" to user.preferredLanguage.name,
                "assignedFacilityId" to (user.assignedFacilityId ?: ""),
                "isLoggedIn" to true,
                "lastLoginTime" to user.lastLoginTime,
                "lastLoginFormatted" to dateStr
            )

            // Store active user profile
            firestore.collection("users").document(docKey).set(userData).await()

            // Also record in login_audit_trail collection for tracking all logins
            val auditLog = hashMapOf<String, Any>(
                "userDocKey" to docKey,
                "role" to user.role.name,
                "identifier" to (email ?: user.phoneNumber),
                "timestamp" to user.lastLoginTime,
                "loginDate" to dateStr
            )
            firestore.collection("login_history").add(auditLog).await()
            Log.d(TAG, "Successfully synced user login for ${user.role} to Firestore ($docKey)")
        } catch (e: Exception) {
            Log.w(TAG, "Failed syncing user login to Firestore: ${e.message}")
        }
    }

    /**
     * Pushes local facility state to Firestore & Realtime DB
     */
    suspend fun syncFacilityToCloud(facility: FacilityEntity) {
        try {
            firestore.collection("facilities").document(facility.id).set(facility).await()
            realtimeDb.getReference("facilities/${facility.id}").setValue(facility).await()
        } catch (e: Exception) {
            Log.w(TAG, "Failed syncing facility ${facility.id} to cloud: ${e.message}")
        }
    }

    /**
     * Pushes a new cleaning duty assignment to Firestore
     */
    suspend fun syncCleaningDuty(duty: CleaningDutyEntity) {
        try {
            firestore.collection("cleaning_duties").document(duty.id).set(duty).await()
            realtimeDb.getReference("active_duties/${duty.id}").setValue(duty).await()
        } catch (e: Exception) {
            Log.w(TAG, "Failed syncing cleaning duty ${duty.id}: ${e.message}")
        }
    }

    /**
     * Pushes an active escalation to Firestore
     */
    suspend fun syncEscalation(escalation: EscalationEntity) {
        try {
            firestore.collection("escalations").document(escalation.id).set(escalation).await()
            realtimeDb.getReference("escalations/${escalation.id}").setValue(escalation).await()
        } catch (e: Exception) {
            Log.w(TAG, "Failed syncing escalation ${escalation.id}: ${e.message}")
        }
    }

    /**
     * Submits a citizen report to Firestore
     */
    suspend fun syncCitizenReport(report: CitizenReportEntity) {
        try {
            firestore.collection("citizen_reports").document(report.id).set(report).await()
        } catch (e: Exception) {
            Log.w(TAG, "Failed syncing report ${report.id}: ${e.message}")
        }
    }

    /**
     * Listen for real-time sensor updates on a specific facility
     */
    fun listenToFacilitySensors(
        facilityId: String,
        onUpdate: (pci: Int, ammonia: Float, flowRate: Float) -> Unit
    ): ListenerRegistration {
        return firestore.collection("facilities").document(facilityId)
            .addSnapshotListener { snapshot, e ->
                if (e != null || snapshot == null || !snapshot.exists()) return@addSnapshotListener
                val pci = snapshot.getLong("pciScore")?.toInt() ?: 75
                val ammonia = snapshot.getDouble("ammoniaPpm")?.toFloat() ?: 2.0f
                val flow = snapshot.getDouble("flushFlowRate")?.toFloat() ?: 5.0f
                onUpdate(pci, ammonia, flow)
            }
    }
}
