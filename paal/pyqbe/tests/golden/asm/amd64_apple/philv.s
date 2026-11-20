.text
.balign 16
.globl _t0
_t0:
	endbr64
	movl $128, %edx
	movl $256, %eax
.p2align 4
Lbb1:
	movl %edx, %ecx
	movl %eax, %edx
	shrl $1, %edx
	jz Lbb3
	movl %ecx, %eax
	jmp Lbb1
Lbb3:
	ret
/* end function t0 */

.text
.balign 16
.globl _t1
_t1:
	endbr64
	movl $256, %eax
	movl $128, %edx
.p2align 4
Lbb5:
	movl %edx, %ecx
	movl %eax, %edx
	shrl $1, %edx
	jz Lbb7
	movl %ecx, %eax
	jmp Lbb5
Lbb7:
	ret
/* end function t1 */

