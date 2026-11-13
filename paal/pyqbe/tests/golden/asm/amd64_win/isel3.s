.text
.balign 16
.globl slt
slt:
	endbr64
	cmpl %edx, %ecx
	setl %al
	movzbl %al, %eax
	ret
/* end function slt */

.text
.balign 16
.globl sle
sle:
	endbr64
	cmpl %edx, %ecx
	setle %al
	movzbl %al, %eax
	ret
/* end function sle */

.text
.balign 16
.globl sgt
sgt:
	endbr64
	cmpl %edx, %ecx
	setg %al
	movzbl %al, %eax
	ret
/* end function sgt */

.text
.balign 16
.globl sge
sge:
	endbr64
	cmpl %edx, %ecx
	setge %al
	movzbl %al, %eax
	ret
/* end function sge */

.text
.balign 16
.globl ult
ult:
	endbr64
	cmpl %edx, %ecx
	setb %al
	movzbl %al, %eax
	ret
/* end function ult */

.text
.balign 16
.globl ule
ule:
	endbr64
	cmpl %edx, %ecx
	setbe %al
	movzbl %al, %eax
	ret
/* end function ule */

.text
.balign 16
.globl ugt
ugt:
	endbr64
	cmpl %edx, %ecx
	seta %al
	movzbl %al, %eax
	ret
/* end function ugt */

.text
.balign 16
.globl uge
uge:
	endbr64
	cmpl %edx, %ecx
	setae %al
	movzbl %al, %eax
	ret
/* end function uge */

.text
.balign 16
.globl eq
eq:
	endbr64
	cmpl %edx, %ecx
	setz %al
	movzbl %al, %eax
	ret
/* end function eq */

.text
.balign 16
.globl ne
ne:
	endbr64
	cmpl %edx, %ecx
	setnz %al
	movzbl %al, %eax
	ret
/* end function ne */

