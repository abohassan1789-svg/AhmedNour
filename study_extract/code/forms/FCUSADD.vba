Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database

Private Sub btnEDIT_Click()
On Error Resume Next

 Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.z1.Enabled = True
Me.z1.Locked = False

Me.z2.Enabled = True
Me.z2.Locked = False

Me.z3.Enabled = True
Me.z3.Locked = False
Me.z4.Enabled = True
Me.z4.Locked = False
Me.z5.Enabled = True
Me.z5.Locked = False
Me.z6.Enabled = True
Me.z6.Locked = False
Me.z7.Enabled = True
Me.z7.Locked = False
Me.z8.Enabled = True
Me.z8.Locked = False
Me.z9.Enabled = True
Me.z9.Locked = False


Me.z11.Enabled = True
Me.z11.Locked = False

Me.z12.Enabled = True
Me.z12.Locked = False

Me.z13.Enabled = True
Me.z13.Locked = False



End Sub

Private Sub btnnew_Click()
On Error Resume Next

 Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.z1.Enabled = True
Me.z1.Locked = False

Me.z2.Enabled = True
Me.z2.Locked = False

Me.z3.Enabled = True
Me.z3.Locked = False
Me.z4.Enabled = True
Me.z4.Locked = False
Me.z5.Enabled = True
Me.z5.Locked = False
Me.z6.Enabled = True
Me.z6.Locked = False
Me.z7.Enabled = True
Me.z7.Locked = False
Me.z8.Enabled = True
Me.z8.Locked = False
Me.z9.Enabled = True
Me.z9.Locked = False

Me.z11.Enabled = True
Me.z11.Locked = False

Me.z12.Enabled = True
Me.z12.Locked = False

Me.z13.Enabled = True
Me.z13.Locked = False

DoCmd.GoToRecord , , acNewRec


End Sub

Private Sub btnSave_Click()
On Error GoTo ahmed:
Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.z1.Enabled = False
Me.z1.Locked = True

Me.z2.Enabled = False
Me.z2.Locked = True

Me.z3.Enabled = False
Me.z3.Locked = True
Me.z4.Enabled = False
Me.z4.Locked = True
Me.z5.Enabled = False
Me.z5.Locked = True
Me.z6.Enabled = False
Me.z6.Locked = True
Me.z7.Enabled = False
Me.z7.Locked = True
Me.z8.Enabled = False
Me.z8.Locked = True
Me.z9.Enabled = False
Me.z9.Locked = True

Me.z11.Enabled = False
Me.z11.Locked = True

Me.z12.Enabled = False
Me.z12.Locked = True

Me.z13.Enabled = False
Me.z13.Locked = True


DoCmd.GoToRecord , , acNewRec
'Me.sr1.Requery
Exit Sub
ahmed:
MsgBox "هذا المشروع موجود من قبل"
Me.Undo
End Sub

Private Sub BtnUndo_Click()
Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.z1.Enabled = False
Me.z1.Locked = True

Me.z2.Enabled = False
Me.z2.Locked = True
Me.z11.Enabled = False
Me.z11.Locked = True

Me.z12.Enabled = False
Me.z12.Locked = True

Me.z13.Enabled = False
Me.z13.Locked = True
Me.z3.Enabled = False
Me.z3.Locked = True
Me.z4.Enabled = False
Me.z4.Locked = True
Me.z5.Enabled = False
Me.z5.Locked = True
Me.z6.Enabled = False
Me.z6.Locked = True
Me.z7.Enabled = False
Me.z7.Locked = True
Me.z8.Enabled = False
Me.z8.Locked = True
Me.z9.Enabled = False
Me.z9.Locked = True
Me.Undo
End Sub

Private Sub C1_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub ch3_Click()
Me.CH1 = False
Me.ch2 = False
Me.ch3 = True
End Sub

Private Sub Command176_Click()
On Error Resume Next

  If MsgBox("هل تريد  حذف العملية ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
               Me.exeal = ""




  
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "تأكد من البيانات"
       End If

End Sub

Private Sub Command193_Click()
DoCmd.Requery
End Sub







Private Sub Command234_Click()
Dim fdialog As Office.fileDialog
Dim filepath As String
Set fdialog = Application.fileDialog(msoFileDialogFilePicker)
With fdialog
.Title = "select image"
.AllowMultiSelect = False
.Filters.Clear
.Filters.add "imagefile", "*.jpg;*.bmb; *.png"

        If .Show Then
        filepath = .SelectedItems(1)
        [imagepath] = filepath
        Else
        Exit Sub
        End If
  End With
End Sub




Private Sub t16_AfterUpdate()

End Sub

Private Sub t17_AfterUpdate()

End Sub

Private Sub t18_AfterUpdate()

End Sub

Private Sub t19_AfterUpdate()

End Sub

Private Sub Command300_Click()
Me.CH1 = False
Me.ch2 = True
Me.ch3 = False
End Sub

Private Sub Command301_Click()
Me.CH1 = False
Me.ch2 = False
Me.ch3 = True
End Sub

Private Sub sr1_AfterUpdate()
'DoCmd.Requery
End Sub

Private Sub sr1_Click()
Me.sr1.Requery
End Sub

Private Sub Command354_Click()
Dim personFolder As String
Dim fileDialog As fileDialog
Dim selectedFile As String
Dim destinationPath As String
Dim fso As Object ' FileSystemObject

On Error GoTo ErrorHandler ' تفعيل معالجة الأخطاء

' إنشاء كائن FileSystemObject
Set fso = CreateObject("Scripting.FileSystemObject")

' التأكد من أن TextBox1 ليس فارغًا
If Trim(Me.z2.Value) = "" Then
    MsgBox "الرجاء إدخال اسم الشخص!", vbExclamation, "تحذير"
    Exit Sub
End If

' تحديد مجلد الحفظ الرئيسي
folderPath = CurrentProject.Path & "\PDF_Files"

' إنشاء مجلد PDF_Files إن لم يكن موجودًا
If Not fso.FolderExists(folderPath) Then
    fso.CreateFolder folderPath
End If

' إنشاء مجلد الشخص داخل PDF_Files
personFolder = folderPath & "\" & Trim(Me.z2.Value)
If Not fso.FolderExists(personFolder) Then
    fso.CreateFolder personFolder
End If

' فتح نافذة اختيار الملف
Set fileDialog = Application.fileDialog(msoFileDialogFilePicker)
With fileDialog
    .Title = "اختر ملف PDF"
    .Filters.Clear
    .Filters.add "ملفات PDF", "*.pdf"
    .AllowMultiSelect = False
    If .Show = -1 Then
        selectedFile = .SelectedItems(1)
    Else
        Exit Sub ' المستخدم لم يحدد ملفًا
    End If
End With

' تحديد مسار الحفظ مع دعم العربية
destinationPath = personFolder & "\" & fso.GetFileName(selectedFile)

Dim counter As Integer
counter = 1

' التحقق مما إذا كان الملف موجودًا وتجنب استبداله
While fso.FileExists(destinationPath)
    destinationPath = personFolder & "\" & "نسخة_" & counter & "_" & fso.GetFileName(selectedFile)
    counter = counter + 1
Wend

' نسخ الملف إلى المجلد الخاص بالشخص
fso.CopyFile selectedFile, destinationPath

MsgBox "تم حفظ الملف بنجاح في: " & vbCrLf & destinationPath, vbInformation, "نجاح"

' تنظيف الذاكرة
Set fileDialog = Nothing
Set fso = Nothing
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "خطأ"
Err.Clear
End Sub

Private Sub Command358_Click()
On Error Resume Next
DoCmd.OpenReport "Sarf", acViewPreview

End Sub

Private Sub Command359_Click()
On Error Resume Next
DoCmd.OpenReport "Sarf", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command363_Click()
Dim folderPath As String
Dim personFolder As String
Dim fileDialog As fileDialog
Dim selectedFile As String
Dim destinationPath As String
Dim fso As Object ' FileSystemObject

On Error GoTo ErrorHandler ' تتفغيل معالجة الأخطاء

'  FileSystemObject
Set fso = CreateObject("Scripting.FileSystemObject")

' ?????? ?? ?? TextBox1 ??? ??????
If Trim(Me.x2.Value) = "" Then
    MsgBox "الرجاء إدخال اسم المشروع!", vbExclamation, "تحذير"
    Exit Sub
End If

' ????? ???? ????? ???????
folderPath = CurrentProject.Path & "\PDF_Customer Payments"

' ????? ???? PDF_Files ?? ?? ??? ???????
If Not fso.FolderExists(folderPath) Then
    fso.CreateFolder folderPath
End If

' ????? ???? ????? ???? PDF_Files
personFolder = folderPath & "\" & Trim(Me.x2.Value)
If Not fso.FolderExists(personFolder) Then
    fso.CreateFolder personFolder
End If

' **??? ???? ?????? ?? ????? Txt**
Me.txt.Value = personFolder

' ??? ????? ?????? ?????
Set fileDialog = Application.fileDialog(msoFileDialogFilePicker)
With fileDialog
    .Title = "اختر ملف PDF"
    .Filters.Clear
    .Filters.add "الملفات PDF", "*.pdf"
    .AllowMultiSelect = False
    If .Show = -1 Then
        selectedFile = .SelectedItems(1)
    Else
        Exit Sub ' ???????? ?? ???? ?????
    End If
End With

' ????? ???? ????? ?? ??? ???????
destinationPath = personFolder & "\" & fso.GetFileName(selectedFile)

Dim counter As Integer
counter = 1

' ?????? ??? ??? ??? ????? ??????? ????? ????????
While fso.FileExists(destinationPath)
    destinationPath = personFolder & "\" & "نسخة_" & counter & "_" & fso.GetFileName(selectedFile)
    counter = counter + 1
Wend

' ??? ????? ??? ?????? ????? ??????
fso.CopyFile selectedFile, destinationPath

MsgBox "تم حفظ الملف بنجاح في: " & vbCrLf & destinationPath, vbInformation, "النجاح"

' ????? ???????
Set fileDialog = Nothing
Set fso = Nothing
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "الخطأ"
Err.Clear

End Sub

Private Sub Command364_Click()
Dim folderPath As String

On Error GoTo ErrorHandler ' ????? ?????? ???????

' ?????? ?? ?? ????? Txt ????? ??? ????
If Trim(Me.txt.Value) = "" Then
    MsgBox "?? ??? ????? ???? ??????!", vbExclamation, "?????"
    Exit Sub
End If

' ?????? ??? ?????? ?? ????? Txt
folderPath = Me.txt.Value

' ?????? ??? ??? ??? ?????? ???????
If Dir(folderPath, vbDirectory) <> "" Then
    ' ??? ?????? ???????? ?????? ???????
    Shell "explorer.exe " & Chr(34) & folderPath & Chr(34), vbNormalFocus
Else
    MsgBox "?????? ??? ?????!", vbCritical, "???"
End If

Exit Sub

ErrorHandler:
MsgBox "??? ???: " & Err.Description, vbCritical, "???"
Err.Clear

End Sub

Private Sub Command365_Click()
Dim folderPath As String
Dim personFolder As String
Dim fileDialog As fileDialog
Dim selectedFile As String
Dim destinationPath As String
Dim fso As Object ' FileSystemObject

On Error GoTo ErrorHandler ' ????? ?????? ???????

' ????? ???? FileSystemObject
Set fso = CreateObject("Scripting.FileSystemObject")

' ?????? ?? ????? ??? ???????
If Trim(Me.x2.Value) = "" Then
    MsgBox "?????? ????? ??? ???????!", vbExclamation, "?????"
    Exit Sub
End If

' ????? ???? ???? PDF_Contractors
folderPath = CurrentProject.Path & "\PDF_Customer ADD Work"

' ????? ?????? ??? ?? ??? ???????
If Not fso.FolderExists(folderPath) Then
    fso.CreateFolder folderPath
End If

' ????? ???? ???? ??????? ???? PDF_Contractors
personFolder = folderPath & "\" & Trim(Me.x2.Value)
If Not fso.FolderExists(personFolder) Then
    fso.CreateFolder personFolder
End If

' **??? ?????? ?? TextBox**
Me.txt.Value = personFolder

' ??? ???? ???? ??????? ?????
Set fileDialog = Application.fileDialog(msoFileDialogFilePicker)
With fileDialog
    .Title = "اختر ملف PDF أو صورة"
    .Filters.Clear
    .Filters.add "ملفات PDF الصور", "*.pdf; *.jpg; *.jpeg; *.png; *.bmp; *.gif"
    .AllowMultiSelect = False
    If .Show = -1 Then
        selectedFile = .SelectedItems(1)
    Else
        Exit Sub ' ????? ??????? ??? ?? ??? ????????
    End If
End With

' ????? ?????? ??????
destinationPath = personFolder & "\" & fso.GetFileName(selectedFile)

Dim counter As Integer
counter = 1

' ?????? ?? ??? ???? ????? ???? ?????? ?????? ????? ??? ??? ?????
While fso.FileExists(destinationPath)
    destinationPath = personFolder & "\" & "نسخة_" & counter & "_" & fso.GetFileName(selectedFile)
    counter = counter + 1
Wend

' ??? ????? ??? ?????? ??????
fso.CopyFile selectedFile, destinationPath

' **??? ?????? ?????? ?? ????? x2**
Me.x3.Value = destinationPath

MsgBox "تم الحفظ بنجاح في: " & vbCrLf & destinationPath, vbInformation, "النجاح"

' ????? ???????
Set fileDialog = Nothing
Set fso = Nothing
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "الخطأ"
Err.Clear
End Sub

Private Sub Command367_Click()
Dim filepath As String

On Error GoTo ErrorHandler ' تفعيل معالجة الأخطاء

' التحقق من أن الحقل x2 يحتوي على مسار صالح
If Trim(Me.x3.Value) = "" Then
    MsgBox "لم يتم العثور على مسار الملف!", vbExclamation, "تحذير"
    Exit Sub
End If

filepath = Me.x3.Value ' الحصول على المسار من الحقل x2

' التحقق مما إذا كان الملف موجودًا
If Dir(filepath) = "" Then
    MsgBox "الملف غير موجود في المسار المحدد!", vbCritical, "خطأ"
    Exit Sub
End If

' فتح الملف باستخدام البرنامج الافتراضي
Call Shell("explorer.exe " & Chr(34) & filepath & Chr(34), vbNormalFocus)
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "الخطأ"
Err.Clear
End Sub

Private Sub sr2_AfterUpdate()
'DoCmd.Requery
End Sub

Private Sub Command273_Click()
DoCmd.Requery
End Sub

Private Sub Form_Timer()
'On Error Resume Next
'time.Value = Format(Now(), "HH:MM:SS AM/PM")
'Me.lblscrollinglabel.Caption = Mid(Me.lblscrollinglabel.Caption, 2, _
'(Len(Me.lblscrollinglabel.Caption) - 1)) & Left(Me.lblscrollinglabel.Caption, 1)
End Sub

Private Sub sr2_DblClick(Cancel As Integer)
DoCmd.OpenForm "d3"
End Sub

Private Sub t2_AfterUpdate()

End Sub

Private Sub t2_DblClick(Cancel As Integer)
DoCmd.OpenForm "d4"
End Sub

Private Sub t3_AfterUpdate()

End Sub

Private Sub t3_DblClick(Cancel As Integer)
DoCmd.OpenForm "d3"
End Sub

Private Sub z11_AfterUpdate()
'Me.z2 = DLookup("[Cuspr]![id]", "[Cuspr]", "[Cuspr]![CusName]=[z11]")
End Sub

Private Sub z2_AfterUpdate()
Me.z11 = DLookup("[Cuspr]![CusName]", "[Cuspr]", "[Cuspr]![id]=[z2]")
End Sub

Private Sub z3_AfterUpdate()

End Sub

Private Sub z4_AfterUpdate()
'Me.z5 = DateDiff("m", [z3], [z4])
End Sub

Private Sub z6_AfterUpdate()
'Me.z7 = Me.z6 * Me.z5
End Sub

Private Sub z7_AfterUpdate()
'Me.z6 = Me.z7 / Me.z5
End Sub