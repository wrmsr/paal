.text
.balign 16
.globl f
f:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	lb t0, a
	sext.b t0, t0
	xor t0, t0, -1
	seqz a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type f, @function
.size f, .-f
/* end function f */

.text
.balign 16
.globl g
g:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
.L2:
	beqz a0, .L2
	zext.h t1, a0
	li t0, 65536
	or t0, t1, t0
	srlw t0, t0, 1
	li t2, 65537
	or t1, t1, t2
	or t0, t0, t1
	zext.h a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type g, @function
.size g, .-g
/* end function g */

.section .note.GNU-stack,"",@progbits
