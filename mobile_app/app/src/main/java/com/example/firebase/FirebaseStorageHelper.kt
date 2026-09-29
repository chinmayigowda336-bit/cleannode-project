package com.example.firebase

import android.net.Uri
import com.google.firebase.storage.FirebaseStorage
import kotlinx.coroutines.tasks.await
import java.util.UUID

object FirebaseStorageHelper {

    private val storage by lazy { FirebaseStorage.getInstance() }

    suspend fun uploadProofOfCleaning(dutyId: String, imageUri: Uri): Result<String> {
        return try {
            val fileName = "proof_${dutyId}_${UUID.randomUUID().toString().take(6)}.jpg"
            val ref = storage.reference.child("cleaning_proofs/$dutyId/$fileName")
            ref.putFile(imageUri).await()
            val downloadUrl = ref.downloadUrl.await().toString()
            Result.success(downloadUrl)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun uploadProofOfCleaningBytes(dutyId: String, bytes: ByteArray): Result<String> {
        return try {
            val fileName = "proof_${dutyId}_${UUID.randomUUID().toString().take(6)}.jpg"
            val ref = storage.reference.child("cleaning_proofs/$dutyId/$fileName")
            ref.putBytes(bytes).await()
            val downloadUrl = ref.downloadUrl.await().toString()
            Result.success(downloadUrl)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun uploadCitizenReportPhoto(reportId: String, imageUri: Uri): Result<String> {
        return try {
            val fileName = "report_${reportId}_${UUID.randomUUID().toString().take(6)}.jpg"
            val ref = storage.reference.child("citizen_reports/$reportId/$fileName")
            ref.putFile(imageUri).await()
            val downloadUrl = ref.downloadUrl.await().toString()
            Result.success(downloadUrl)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun uploadCitizenReportPhotoBytes(reportId: String, bytes: ByteArray): Result<String> {
        return try {
            val fileName = "report_${reportId}_${UUID.randomUUID().toString().take(6)}.jpg"
            val ref = storage.reference.child("citizen_reports/$reportId/$fileName")
            ref.putBytes(bytes).await()
            val downloadUrl = ref.downloadUrl.await().toString()
            Result.success(downloadUrl)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
