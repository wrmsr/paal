.text
.balign 16
.globl slt
slt:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setl %al
	ret
.type slt, @function
.size slt, .-slt
/* end function slt */

.text
.balign 16
.globl sle
sle:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setle %al
	ret
.type sle, @function
.size sle, .-sle
/* end function sle */

.text
.balign 16
.globl sgt
sgt:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setg %al
	ret
.type sgt, @function
.size sgt, .-sgt
/* end function sgt */

.text
.balign 16
.globl sge
sge:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setge %al
	ret
.type sge, @function
.size sge, .-sge
/* end function sge */

.text
.balign 16
.globl ult
ult:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setb %al
	ret
.type ult, @function
.size ult, .-ult
/* end function ult */

.text
.balign 16
.globl ule
ule:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setbe %al
	ret
.type ule, @function
.size ule, .-ule
/* end function ule */

.text
.balign 16
.globl ugt
ugt:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	seta %al
	ret
.type ugt, @function
.size ugt, .-ugt
/* end function ugt */

.text
.balign 16
.globl uge
uge:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setae %al
	ret
.type uge, @function
.size uge, .-uge
/* end function uge */

.text
.balign 16
.globl eq
eq:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setz %al
	ret
.type eq, @function
.size eq, .-eq
/* end function eq */

.text
.balign 16
.globl ne
ne:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setnz %al
	ret
.type ne, @function
.size ne, .-ne
/* end function ne */

.section .note.GNU-stack,"",@progbits
